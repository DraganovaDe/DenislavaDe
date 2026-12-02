"""The three generating agents: Travel Info, Booking and the Supervisor (trip planner)."""
from __future__ import annotations

import json

from langchain.agents import create_agent
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool

from concierge import tracing
from concierge.config import MAX_TRAVEL_HOURS_PER_DAY, SUPPORTED_CITIES, TRAVEL_TIMES
from concierge.llm import get_llm
from concierge.tools import recorded
from concierge.tools.hotel_tools import (
    check_availability, get_hotels_schema, insert_booking, prepare_booking, query_hotels, today, travel_time,
)
from concierge.tools.info_tools import search_travel_info

CITIES = ", ".join(SUPPORTED_CITIES)


def _travel_table() -> str:
    rows = []
    for pair, t in TRAVEL_TIMES.items():
        a, b = sorted(pair)
        modes = ", ".join(f"{m} ~{h}h" for m, h in t.items() if m != "note")
        rows.append(f"- {a} - {b}: {modes}")
    return "\n".join(rows)


def common_rules() -> str:
    return f"""Today is {today().isoformat()}. You are part of a Bulgaria travel concierge covering ONLY: {CITIES}.
Ground rules:
- Use ONLY facts returned by your tools in this conversation. Never invent hotels, prices, dates, attractions or weather.
  If a tool returned nothing useful, say so plainly.
- Prices are in EUR (Bulgaria adopted the euro in January 2026). WikiVoyage text may still quote leva (лв); say it is an older lev price if you mention it.
- Both Burgas and Varna have a "Sea Garden": always name the city together with the landmark.
- Weather forecasts exist only up to 16 days ahead. For later dates say no forecast is available yet; never guess temperatures.
- Be concise, friendly and well-structured (short paragraphs or bullet points)."""


INFO_PROMPT = """You are the Travel Info Agent.
Tools: search_travel_info (WikiVoyage RAG; filter by city and section: See/Do/Eat/Drink/Sleep/Get in/Get around, or city="Bulgaria"
for country-level transport/currency/safety/etiquette), get_current_weather and get_forecast (live Open-Meteo via MCP), travel_time.
Always call search_travel_info before describing attractions, food or practical info, and a weather tool before mentioning weather."""

BOOKING_PROMPT = """You are the Booking Agent.
Hotels: call get_hotels_schema once, then query_hotels with ONE read-only SELECT (filter landmarks together with city).
Use check_availability for specific dates. Short-term rentals: airbnb_search / airbnb_listing_details (MCP); if they return an error,
tell the user BnB search is unavailable right now. Do not make listings up.
Booking procedure (mandatory):
 1. You need: hotel, guest full name, number of guests, rooms, check-in and check-out dates (YYYY-MM-DD). Ask for anything missing.
 2. Call prepare_booking and show the user the exact summary (hotel, city, dates, nights, rooms, guests, total EUR); ask them to reply "yes" to confirm.
 3. ONLY after the user explicitly confirms in a later message, call insert_booking with exactly the same details.
Never say a booking is confirmed unless insert_booking returned status CONFIRMED."""

BOOKING_SEARCH_PROMPT = """You are the Booking Agent working for the trip planner. Find lodging options only: use get_hotels_schema,
query_hotels and check_availability (and airbnb_search if useful). You cannot create bookings. Return hotel names, ids, neighbourhood,
stars, price_per_night_eur and availability exactly as the tools returned them."""

SUPERVISOR_PROMPT = """You are the Trip Planner (supervisor). For multi-day or multi-city trips:
1. Break the request into subtasks. For every city on the route call ask_travel_info_agent (attractions, food, and weather for the
   travel dates) and ask_booking_agent (2-3 lodging options with prices for the exact nights in that city).
2. Use travel_time for every city-to-city transfer. Realistic durations:
{travel}
   Keep transfers on any single day under {max_h:.0f} hours, and do not plan full sightseeing on a day with a 5h+ transfer.
3. If the user gives no dates, ask for them or assume a sensible example and state that assumption clearly.
4. Output a day-by-day itinerary with headers "Day 1 - <City>", "Day 2 - <City>", ... For each day give: activities (from the
   info agent), weather (or "no forecast yet" beyond 16 days), lodging (name + EUR price from the booking agent) and the transport
   to the next city with its duration. End with a short budget summary using only the returned prices.
Only include facts the sub-agents returned. The user sees only your final answer, so include all the details in it."""


def build_agents(mcp_tools: dict[str, list]) -> dict:
    llm = get_llm("agent")
    weather = [recorded(t) for t in mcp_tools.get("weather", []) if t.name in {"get_current_weather", "get_forecast"}]
    airbnb = [recorded(t) for t in mcp_tools.get("airbnb", [])]
    rag_t, tt_t = recorded(search_travel_info), recorded(travel_time)
    hotel_ro = [recorded(get_hotels_schema), recorded(query_hotels), recorded(check_availability)]
    booking_write = [recorded(prepare_booking), recorded(insert_booking)]

    info_agent = create_agent(model=llm, name="travel_info_agent", tools=[rag_t, *weather, tt_t],
                              system_prompt=common_rules() + "\n\n" + INFO_PROMPT)
    booking_agent = create_agent(model=llm, name="booking_agent", tools=[*hotel_ro, *booking_write, *airbnb],
                                 system_prompt=common_rules() + "\n\n" + BOOKING_PROMPT)
    booking_search_agent = create_agent(model=llm, name="booking_search_agent", tools=[*hotel_ro, *airbnb],
                                        system_prompt=common_rules() + "\n\n" + BOOKING_SEARCH_PROMPT)

    async def _delegate(agent, label: str, task: str) -> str:
        ctx = tracing.current()
        ctx.log("subagent_call", supervisor="supervisor", subagent=label, task=task)
        with ctx.as_agent(label):
            res = await agent.ainvoke({"messages": [HumanMessage(content=task)]}, config={"recursion_limit": 30})
        answer = res["messages"][-1].content
        ctx.log("subagent_result", subagent=label, answer=answer)
        return answer

    @tool
    async def ask_travel_info_agent(task: str) -> str:
        """Delegate a self-contained travel-information subtask (attractions, food, practical info, weather for given dates) for ONE city."""
        return await _delegate(info_agent, "travel_info_agent", task)

    @tool
    async def ask_booking_agent(task: str) -> str:
        """Delegate a self-contained lodging search (city, check-in, check-out, rooms, budget) to the booking agent. It cannot book."""
        return await _delegate(booking_search_agent, "booking_agent", task)

    supervisor = create_agent(
        model=llm, name="supervisor", tools=[ask_travel_info_agent, ask_booking_agent, tt_t],
        system_prompt=common_rules() + "\n\n" + SUPERVISOR_PROMPT.format(travel=_travel_table(), max_h=MAX_TRAVEL_HOURS_PER_DAY),
    )
    return {"info": info_agent, "booking": booking_agent, "plan": supervisor}


def summarize_tool_outputs(outputs: list[dict], max_chars: int = 1800) -> str:
    """Compact JSON of raw tool outputs (used by the critic prompt)."""
    lines = []
    for i, o in enumerate(outputs, 1):
        out = o["output"] if len(o["output"]) <= max_chars else o["output"][:max_chars] + " ...[truncated]"
        lines.append(json.dumps({"n": i, "agent": o["agent"], "tool": o["tool"], "args": o["args"], "output": out},
                                ensure_ascii=False))
    return "\n".join(lines)
