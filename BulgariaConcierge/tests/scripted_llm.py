"""A deterministic, rule-based stand-in chat model for offline tests (no API key needed).

It supports bind_tools / with_structured_output like a real chat model, *really* calls the project's tools
(through create_agent) and writes answers only from the tool outputs. It lets the tests exercise the whole
LangGraph flow - guardrail, router, agents, MCP/SQL/RAG tools, critic loop, booking gate - reproducibly.
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda

from concierge.config import SUPPORTED_CITIES

CITY_RE = re.compile("|".join(map(re.escape, SUPPORTED_CITIES)), re.I)


def _cities(text: str) -> list[str]:
    seen = []
    for m in CITY_RE.finditer(text):
        c = next(x for x in SUPPORTED_CITIES if x.lower() == m.group(0).lower())
        if c not in seen:
            seen.append(c)
    return seen


def _call(name: str, args: dict) -> dict:
    return {"name": name, "args": args, "id": f"call_{uuid.uuid4().hex[:8]}", "type": "tool_call"}


class ScriptedChatModel(BaseChatModel):
    tool_names: list[str] = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):  # noqa: D401
        names = [getattr(t, "name", None) or t.get("name") for t in tools]
        return self.model_copy(update={"tool_names": names})

    def with_structured_output(self, schema, **kwargs):
        def run(messages):
            text = messages[-1][1] if isinstance(messages[-1], tuple) else messages[-1].content
            user = text.split("User message:\n")[-1].split("User request:\n")[-1]
            name = schema.__name__
            if name == "GuardrailDecision":
                return schema(allowed=True, category="ok", reason="scripted", cleaned_query=user.strip())
            if name == "RouteDecision":
                from concierge.router import heuristic_route
                return heuristic_route(user)
            if name == "CritiqueLLM":
                return schema(passed=True, issues=[])
            raise ValueError(name)
        return RunnableLambda(run)

    # ------------------------------------------------------------------ main policy
    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        msg = self._respond(messages)
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def _respond(self, messages) -> AIMessage:
        # tool results since the last human message
        idx = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
        human = messages[idx].content
        results = [m for m in messages[idx + 1:] if isinstance(m, ToolMessage)]
        called = {tc["name"] for m in messages[idx + 1:] if isinstance(m, AIMessage) for tc in m.tool_calls}
        t = set(self.tool_names)
        task = human.split("(Interpreted request:")[0]
        if "[Internal reviewer]" in human:
            # revision: answer from the user's real request, which precedes the review note
            prev = [m for m in messages[:idx] if isinstance(m, HumanMessage)]
            task = prev[-1].content.split("(Interpreted request:")[0] if prev else task
        cities = _cities(task) or ["Sofia"]

        if "ask_travel_info_agent" in t:
            return self._supervisor(task, cities, results, called)
        if "query_hotels" in t:
            return self._booking(task, cities, results, called, messages[:idx])
        if "search_travel_info" in t:
            return self._info(task, cities, results, called)
        return AIMessage(content="OK")

    def _info(self, task, cities, results, called):
        if not called:
            calls = [_call("search_travel_info", {"query": task[:200], "city": cities[0]})]
            if re.search(r"weather|temperature|forecast", task, re.I) and "get_current_weather" in self.tool_names:
                calls.append(_call("get_current_weather", {"city": cities[0]}))
            return AIMessage(content="", tool_calls=calls)
        parts = []
        for r in results:
            data = json.loads(r.content) if r.content.strip().startswith(("{", "[")) else r.content
            if r.name == "get_current_weather" and isinstance(data, dict) and "temperature_c" in data:
                parts.append(f"Right now in {data['city']} it is {data['temperature_c']}°C with {data['conditions']}.")
            elif r.name == "search_travel_info" and isinstance(data, list) and data:
                hit = data[0]
                snippet = hit["text"].split("\n", 1)[-1][:260].rsplit(" ", 1)[0]
                parts.append(f"From the WikiVoyage {hit['city']} guide ({hit['section']}): {snippet}...")
        return AIMessage(content="\n\n".join(parts) or "I couldn't find information on that.")

    def _booking(self, task, cities, results, called, history):
        city = cities[0]
        is_yes = re.match(r"\s*(yes|confirm|ok|sure)", task, re.I)
        if is_yes and "insert_booking" in self.tool_names and not called:
            prev = next((m.content for m in reversed(history) if isinstance(m, AIMessage) and "PENDING:" in m.content), None)
            if prev:
                pending = json.loads(prev.split("PENDING:")[1].strip().splitlines()[0])
                keys = ["hotel_id", "guest_name", "guests", "rooms", "check_in", "check_out"]
                return AIMessage(content="", tool_calls=[_call("insert_booking", {k: pending[k] for k in keys})])
        m = re.search(r"id\s*(\d+)\D+?for\s+([A-Z][a-z]+ [A-Z][a-z]+),\s*(\d+) guests?,\s*(\d+) rooms?,\s*(\d{4}-\d\d-\d\d) to (\d{4}-\d\d-\d\d)", task)
        if m and "prepare_booking" in self.tool_names and not called:
            hid, name, g, r, ci, co = m.groups()
            return AIMessage(content="", tool_calls=[_call("prepare_booking", {"hotel_id": int(hid), "guest_name": name,
                             "guests": int(g), "rooms": int(r), "check_in": ci, "check_out": co})])
        if not called:
            near = re.search(r"near (?:the )?([A-Z][\w ]+?)(?: in| for|[?.,]|$)", task)
            where = f"city = '{city}'" + (f" AND near LIKE '%{near.group(1).strip()}%'" if near else "")
            calls = [_call("query_hotels", {"sql": f"SELECT id, name, neighborhood, stars, price_per_night_eur FROM hotels WHERE {where} ORDER BY price_per_night_eur LIMIT 3"})]
            if re.search(r"airbnb|bnb|apartment|rental", task, re.I) and "airbnb_search" in self.tool_names:
                calls.append(_call("airbnb_search", {"location": f"{city}, Bulgaria", "adults": 2}))
            return AIMessage(content="", tool_calls=calls)
        out = []
        for r in results:
            data = json.loads(r.content) if r.content.strip().startswith("{") else {"error": r.content}
            if r.name == "query_hotels" and data.get("rows"):
                out.append(f"Options in {city}:\n" + "\n".join(
                    f"- **{x['name']}** ({x['neighborhood']}, {x['stars']}★) - €{x['price_per_night_eur']:g} per night"
                    for x in data["rows"]))
            elif r.name == "airbnb_search":
                out.append("Short-term rental (Airbnb) search is unavailable right now: " + str(data.get("error", ""))[:90])
            elif r.name == "prepare_booking" and data.get("booking"):
                b = data["booking"]
                out.append(f"Please confirm: {b['hotel_name']} in {b['city']}, {b['check_in']} to {b['check_out']} "
                           f"({b['nights']} nights), {b['rooms']} room(s), {b['guests']} guests, total €{b['total_price_eur']:g}. "
                           f"Reply **yes** to book.\nPENDING: {json.dumps(b)}")
            elif r.name == "insert_booking":
                out.append(f"Your booking is confirmed! Booking id {data['booking_id']}, total €{data['total_price_eur']:g}."
                           if data.get("status") == "CONFIRMED" else f"I could not complete the booking: {data.get('error')}")
            elif "error" in data:
                out.append(f"Problem: {data['error']}")
        return AIMessage(content="\n\n".join(out) or "No matching hotels found.")

    def _supervisor(self, task, cities, results, called):
        route = cities if len(cities) > 1 else cities
        if re.search(r"black sea|coast", task, re.I):
            route = list(dict.fromkeys(cities + ["Burgas", "Varna"]))
        if not called:
            calls = []
            for c in route:
                calls.append(_call("ask_travel_info_agent", {"task": f"Top things to see in {c}"}))
                calls.append(_call("ask_booking_agent", {"task": f"Cheapest hotels in {c}"}))
            for a, b in zip(route, route[1:]):
                calls.append(_call("travel_time", {"from_city": a, "to_city": b}))
            return AIMessage(content="", tool_calls=calls)
        info = {}
        lodging = {}
        legs = {}
        for r in results:
            if r.name == "ask_travel_info_agent":
                c = _cities(r.content)[:1] or ["?"]
                info.setdefault(c[0], r.content)
            elif r.name == "ask_booking_agent":
                c = _cities(r.content)[:1] or ["?"]
                lodging.setdefault(c[0], r.content.split("\n")[1] if "\n" in r.content else r.content)
            elif r.name == "travel_time":
                d = json.loads(r.content)
                legs[(d["from"], d["to"])] = d
        m = re.search(r"(\d+)[\s-]*days?", task)
        n = int(m.group(1)) if m else len(route)
        days = []
        per = max(1, n // len(route))
        plan = [route[min(i // per, len(route) - 1)] for i in range(n)]
        for i, c in enumerate(plan, 1):
            prev = plan[i - 2] if i > 1 else None
            head = f"Day {i} - {prev} to {c}" if prev and prev != c else f"Day {i} - {c}"
            lines = [f"### {head}"]
            if prev and prev != c and (prev, c) in legs:
                lg = legs[(prev, c)]
                lines.append(f"Transfer: about {lg['car']}h by car or {lg['train']}h by train.")
            lines.append("Activities: " + info.get(c, "explore the centre")[:220])
            lines.append("Weather: no forecast available yet for these dates.")
            lines.append("Lodging: " + lodging.get(c, "see options")[:160])
            days.append("\n".join(lines))
        return AIMessage(content="\n\n".join(days))
