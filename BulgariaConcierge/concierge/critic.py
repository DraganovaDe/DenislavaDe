"""Reflection / critique: verify a draft answer against the raw tool outputs of this turn.

Two layers:
1. Deterministic checks (always run, no LLM needed): hotels/prices/temperatures must appear in tool data,
   landmarks must match their city, no unsupported cities, booking claims need a real insert, itinerary feasibility.
2. LLM critic (if an LLM is configured): semantic check for invented attractions/facts.
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
from functools import lru_cache

from pydantic import BaseModel, Field

from concierge.agents import summarize_tool_outputs
from concierge.config import (
    FOREIGN_PLACES, HOTELS_DB_PATH, MAX_TRAVEL_HOURS_PER_DAY, OUT_OF_SCOPE_CLOSEST, SHARED_LANDMARKS, SUPPORTED_CITIES,
    UNIQUE_LANDMARK_CITY, travel_time,
)
from concierge.llm import get_llm, llm_configured, structured

log = logging.getLogger("concierge.critic")

WEATHER_TOOLS = {"get_current_weather", "get_forecast"}
LODGING_WORDS = r"(?:Hotel|Inn|Resort|Suites?|Hostel|Guesthouse|Guest House|Lodge|Residence|Palace|Rooms|Apartments?|Retreat|House|Boutique|Grand|Stay)"
NAME_RE = re.compile(rf"\b((?:[A-Z][\w'’.&-]*\s+){{0,5}}{LODGING_WORDS}(?:\s+(?:&\s+)?[A-Z][\w'’.-]*){{0,3}})")
PRICE_RE = re.compile(r"(~|about|around|approx\.?|approximately|roughly|up to|under|less than|from)?\s*"
                      r"(?:€\s?(\d[\d,]*(?:\.\d{1,2})?)|(\d[\d,]*(?:\.\d{1,2})?)\s?(?:EUR|euros?|€))", re.I)
TEMP_RE = re.compile(r"(-?\d+(?:\.\d)?)\s?°\s?C?", re.I)
DAY_RE = re.compile(r"(?im)^[#*\s>-]*day\s+(\d+)\b")
BOOKED_CLAIM = re.compile(r"\b(booking (is )?confirmed|reservation (is )?confirmed|successfully booked|i('ve| have) booked|"
                          r"your booking id|booking reference|confirmation number)\b", re.I)
WORD_NUM = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "a week": 7, "one week": 7}


class CritiqueLLM(BaseModel):
    passed: bool = Field(..., description="True only if every factual claim is supported by the tool outputs")
    issues: list[str] = Field(default_factory=list, description="Specific unsupported or wrong claims; empty if passed")


@lru_cache(maxsize=1)
def hotel_catalog() -> list[dict]:
    con = sqlite3.connect(HOTELS_DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute("SELECT id, name, city, price_per_night_eur FROM hotels")]
    finally:
        con.close()


def _plain(text: str) -> str:
    return re.sub(r"[*_`#]", "", text)


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+|\n+", _plain(text)) if s.strip()]


def _numbers(text: str) -> set[float]:
    return {float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text) if x not in {"-", ","}}


PRICE_EVIDENCE_RE = re.compile(
    r'"[a-z_]*(?:price|total|cost|rate)[a-z_]*":\s*"?[€$]?\s?(\d[\d,]*(?:\.\d+)?)'   # JSON price fields
    r"|[€$£]\s?(\d[\d,]*(?:\.\d+)?)"                                                  # €123 / $123 in text
    r"|(\d[\d,]*(?:\.\d+)?)\s?(?:EUR|euros?|€|лв|leva|BGN)", re.I)


def price_numbers(text: str) -> set[float]:
    """Only numbers that are prices in the evidence (not ids, star ratings or room counts)."""
    out = set()
    for groups in PRICE_EVIDENCE_RE.findall(text):
        val = next(g for g in groups if g)
        out.add(float(val.replace(",", "")))
    return out


def _mentions(term: str, text: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(term)}(?![\w-])", text, re.I) is not None


def deterministic_checks(draft: str, tool_outputs: list[dict], user_query: str, route: str | None) -> list[str]:
    issues: list[str] = []
    plain = _plain(draft)
    evidence = "\n".join(o["output"] + " " + json.dumps(o["args"], default=str) for o in tool_outputs)
    ev_low = evidence.lower()
    catalog = hotel_catalog()

    # 1. hotels from our DB must have been returned by a tool this turn, and be attributed to the right city
    mentioned_db = [h for h in catalog if h["name"].lower() in plain.lower()]
    for h in mentioned_db:
        if h["name"].lower() not in ev_low:
            issues.append(f"Hotel '{h['name']}' is mentioned but no tool returned it this turn.")
        for s in _sentences(draft):
            if h["name"].lower() in s.lower():
                others = [c for c in SUPPORTED_CITIES if c != h["city"] and _mentions(c, s.replace(h["name"], ""))]
                if others and not _mentions(h["city"], s.replace(h["name"], "")):
                    issues.append(f"'{h['name']}' is in {h['city']}, but the answer places it in {others[0]}.")

    # 2. other lodging-like names must appear somewhere in the evidence (DB rows, Airbnb results or RAG text)
    db_names = {h["name"].lower() for h in catalog}
    for m in {m.strip() for m in NAME_RE.findall(plain)}:
        words = m.split()
        if len(words) < 2 or m.lower() in db_names:
            continue
        candidates = [" ".join(words[i:]) for i in range(len(words) - 1)]
        if any(c.lower() in ev_low or c.lower() in db_names for c in candidates):
            continue
        if any(m.lower() in n or n in m.lower() for n in db_names):
            continue
        if words[-1].lower() in {"house", "palace", "grand", "boutique", "stay"} and not re.search(r"hotel|inn|hostel", m, re.I):
            continue  # e.g. "Parliament House", "Royal Palace" are sights, not lodging
        issues.append(f"Accommodation '{m}' does not appear in any tool output (possible hallucination).")

    # 3. prices must come from tool data (allow n x price for totals, and sums of two such totals)
    ev_nums = price_numbers(evidence)
    base = {round(n * k, 2) for n in ev_nums if 0 < n < 20000 for k in range(1, 31)}
    allowed = base | ({round(a + b, 2) for a in base for b in base} if len(base) < 1500 else set())
    for qual, p1, p2 in PRICE_RE.findall(draft):
        val = float((p1 or p2).replace(",", ""))
        if qual:  # explicitly approximate ("about €300") -> skip
            continue
        if not any(abs(val - a) <= 1.0 for a in allowed):
            issues.append(f"Price €{val:g} does not match any price in the tool data.")

    # 4. temperatures must match weather tool output (or appear in retrieved text)
    temps = [float(t) for t in TEMP_RE.findall(draft) if "°" in draft]
    weather_vals: list[float] = []
    for o in tool_outputs:
        if o["tool"] in WEATHER_TOOLS:
            weather_vals += [float(v) for v in re.findall(r'"(?:temperature_c|feels_like_c|max_c|min_c)":\s*(-?\d+(?:\.\d+)?)', o["output"])]
    for t in temps:
        if weather_vals and any(abs(t - w) <= 1.0 for w in weather_vals):
            continue
        if any(abs(t - n) < 0.01 for n in _numbers(" ".join(o["output"] for o in tool_outputs if o["tool"] not in WEATHER_TOOLS))):
            continue  # e.g. climate sentence in a WikiVoyage chunk
        issues.append(f"Temperature {t:g}°C is not supported by the weather tool output"
                      + ("" if weather_vals else " (no weather tool returned data this turn)") + ".")

    # 5. landmarks unique to one city must not be attached to another city
    for s in _sentences(draft):
        for lm, lm_city in UNIQUE_LANDMARK_CITY.items():
            if _mentions(lm, s):
                cities = [c for c in SUPPORTED_CITIES if _mentions(c, s)]
                if cities and lm_city not in cities:
                    issues.append(f"Landmark '{lm}' belongs to {lm_city}, but the answer associates it with {cities[0]}.")

        for lm, lm_cities in SHARED_LANDMARKS.items():
            if _mentions(lm, s):
                cities = [c for c in SUPPORTED_CITIES if _mentions(c, s)]
                if cities and not set(cities) & set(lm_cities):
                    issues.append(f"'{lm.title()}' exists only in {' and '.join(lm_cities)}, not in {cities[0]}.")

    # 6. unsupported destinations (allowed only if a tool mentioned them, e.g. a 'Go next' day-trip note)
    for place in list(OUT_OF_SCOPE_CLOSEST) + sorted(FOREIGN_PLACES):
        if _mentions(place, plain) and place not in ev_low and not _mentions(place, user_query):
            issues.append(f"'{place.title()}' is outside the supported cities and not backed by tool data.")

    # 7. booking claims require a successful insert_booking
    if BOOKED_CLAIM.search(plain) and not any(o["tool"] == "insert_booking" and '"CONFIRMED"' in o["output"] for o in tool_outputs):
        issues.append("The answer claims a booking was made, but insert_booking did not return CONFIRMED.")

    # 8. itinerary feasibility
    if route == "plan":
        issues += itinerary_checks(draft, user_query)
    return list(dict.fromkeys(issues))  # de-duplicate, keep order


def itinerary_checks(draft: str, user_query: str) -> list[str]:
    issues: list[str] = []
    plain = _plain(draft)
    marks = list(DAY_RE.finditer(plain))
    if not marks:
        return issues
    want = None
    m = re.search(r"\b(\d+|two|three|four|five|six|seven|eight|nine|ten)[\s-]*days?\b|\b(a|one) week\b", user_query, re.I)
    if m:
        tok = m.group(0).lower()
        want = 7 if "week" in tok else int(m.group(1)) if m.group(1) and m.group(1).isdigit() else WORD_NUM.get(m.group(1).lower() if m.group(1) else "", None)
    day_nums = sorted({int(x.group(1)) for x in marks})
    if want and max(day_nums) != want:
        issues.append(f"The user asked for {want} days but the itinerary has {max(day_nums)} day(s).")
    prev_city = None
    for i, mk in enumerate(marks):
        block = plain[mk.start(): marks[i + 1].start() if i + 1 < len(marks) else len(plain)]
        header = block.splitlines()[0]
        seq = [c for c in sorted(SUPPORTED_CITIES, key=lambda c: (header + block).find(c)) if _mentions(c, header + " " + block)]
        header_cities = [c for c in SUPPORTED_CITIES if _mentions(c, header)]
        if header_cities:  # the header defines the route of the day (e.g. "Day 3 - Plovdiv to Burgas")
            seq = sorted(header_cities, key=lambda c: header.find(c))
            body = block[len(header):]
            # onward legs named in the body ("... then drive to Plovdiv")
            for mv in re.finditer(r"\b(?:drive|train|bus|fly|head|continue|travel|transfer|go)\w*\s+(?:\w+\s+){0,3}?to\s+("
                                  + "|".join(map(re.escape, SUPPORTED_CITIES)) + r")\b", body, re.I):
                c = next(x for x in SUPPORTED_CITIES if x.lower() == mv.group(1).lower())
                if c != seq[-1]:
                    seq.append(c)
        if prev_city and seq and seq[0] != prev_city:
            seq = [prev_city] + seq
        flight = re.search(r"\b(fly|flight)\b", block, re.I)
        hours = 0.0
        for a, b in zip(seq, seq[1:]):
            t = travel_time(a, b)
            if t:
                hours += t.get("flight", t["car"]) if flight and "flight" in t else min(t["car"], t.get("train", 99))
        if hours > MAX_TRAVEL_HOURS_PER_DAY:
            issues.append(f"Day {mk.group(1)} needs about {hours:g}h of travel ({' -> '.join(seq)}), which is not realistic in one day.")
        if seq:
            prev_city = seq[-1]
    return issues


CRITIC_PROMPT = """You are a strict fact-checking critic for a Bulgaria travel concierge (Sofia, Plovdiv, Stara Zagora, Burgas, Varna).
Compare the DRAFT answer with the RAW TOOL OUTPUTS. Fail the draft if it:
- names hotels, rentals, prices, dates or availability that are not in the tool outputs;
- states weather that differs from the weather tool output, or gives weather when no forecast was returned;
- describes attractions, restaurants or facts that are not supported by the retrieved WikiVoyage text;
- covers cities other than the 5 supported ones, or attaches a landmark to the wrong city (Burgas and Varna both have a Sea Garden);
- contains an itinerary that is physically impossible (e.g. Sofia-Varna is ~5-6h by car or ~1h by plane);
- claims a booking was made without an insert_booking result with status CONFIRMED.
General travel advice and asking the user clarifying questions are fine. Do not fail for style. List each issue concretely."""


def llm_critique(draft: str, tool_outputs: list[dict], user_query: str) -> CritiqueLLM:
    llm = structured(get_llm("critic"), CritiqueLLM)
    evidence = summarize_tool_outputs(tool_outputs)[:24000] or "(no tools were called)"
    return llm.invoke([
        ("system", CRITIC_PROMPT),
        ("human", f"USER REQUEST:\n{user_query}\n\nRAW TOOL OUTPUTS (JSON lines):\n{evidence}\n\nDRAFT ANSWER:\n{draft}"),
    ])


def critique(draft: str, tool_outputs: list[dict], user_query: str, route: str | None) -> dict:
    det = deterministic_checks(draft, tool_outputs, user_query, route)
    llm_issues: list[str] = []
    llm_checked = False
    if llm_configured():
        try:
            res = llm_critique(draft, tool_outputs, user_query)
            llm_checked = True
            llm_issues = [] if res.passed else (res.issues or ["LLM critic failed the draft without details."])
        except Exception as exc:  # noqa: BLE001
            log.warning("LLM critic failed: %s", exc)
    issues = det + [f"[llm] {i}" for i in llm_issues]
    return {"pass": not issues, "issues": issues, "deterministic_issues": det, "llm_issues": llm_issues,
            "llm_checked": llm_checked}
