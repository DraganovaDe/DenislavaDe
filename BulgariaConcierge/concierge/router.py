"""Router node logic: structured (Pydantic) classification into info / booking / plan."""
from __future__ import annotations

import logging
import re
from typing import Literal

from pydantic import BaseModel, Field

from concierge.llm import get_llm, llm_configured, structured

log = logging.getLogger("concierge.router")

Route = Literal["info", "booking", "plan"]


class RouteDecision(BaseModel):
    route: Route = Field(..., description="info = facts/attractions/weather/practical info for one place; "
                                          "booking = hotels, rentals, availability, prices, making a booking; "
                                          "plan = multi-day or multi-city trip planning / itinerary")
    reason: str = Field(..., description="One short sentence justifying the route")


ROUTER_PROMPT = """You route requests for a Bulgaria travel concierge (Sofia, Plovdiv, Stara Zagora, Burgas, Varna).
- "info": questions about attractions, food, nightlife, transport, currency, safety, etiquette or weather.
- "booking": hotels, Airbnb/BnB, room availability, prices per night, making/confirming a booking, or replies that give
  booking details (names, dates, number of guests) to a booking question.
- "plan": multi-day or multi-city trips, itineraries, "N days in ...", "Sofia to the Black Sea coast", combined
  activities + lodging + transport planning.
Use the previous assistant message to interpret short follow-ups."""

PLAN_RE = re.compile(r"\b(\d+|two|three|four|five|six|seven|ten)[\s-]*(day|days|night|nights)\b|itinerar|\bweek\b|"
                     r"plan (a|my|the)|road\s*trip|\broute\b|coast trip|multi-?city", re.I)
BOOK_RE = re.compile(r"\b(hotels?|hostels?|rooms?|book|booking|reserve|reservation|stay|accommodations?|airbnb|bnb|"
                     r"apartments?|rentals?|per night|available|availability|check[- ]?in|check[- ]?out|lodging)\b", re.I)


def heuristic_route(text: str) -> RouteDecision:
    if PLAN_RE.search(text):
        return RouteDecision(route="plan", reason="Keyword heuristic: multi-day / itinerary request")
    if BOOK_RE.search(text):
        return RouteDecision(route="booking", reason="Keyword heuristic: accommodation request")
    return RouteDecision(route="info", reason="Keyword heuristic: general travel information")


def route(text: str, last_assistant: str | None = None) -> tuple[RouteDecision, str]:
    if llm_configured():
        try:
            llm = structured(get_llm("router"), RouteDecision)
            ctx = f"Previous assistant message:\n{last_assistant[:1200]}\n\n" if last_assistant else ""
            return llm.invoke([("system", ROUTER_PROMPT), ("human", f"{ctx}User request:\n{text}")]), "llm"
        except Exception as exc:  # noqa: BLE001
            log.warning("LLM router failed (%s); using heuristic", exc)
    return heuristic_route(text), "heuristic"
