"""Hotel tools: read-only text-to-SQL over `hotels`, availability check, and the 2-step booking gate.

Safety model
------------
* query_hotels: the LLM writes SQL, but it runs on a read-only connection (mode=ro) with a SQLite
  authorizer that only allows SELECT/READ on the `hotels` table. `bookings` (guest names) is never readable,
  and any write/DDL/PRAGMA/ATTACH is rejected by the database engine itself, not by regex.
* insert_booking: the only write path; fully parameterised; refuses unless prepare_booking proposed exactly
  these details in an earlier turn AND the user's latest message confirmed them.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3

from langchain_core.tools import tool

from concierge import tracing
from concierge.config import HOTELS_DB_PATH, SUPPORTED_CITIES, TODAY_OVERRIDE, canonical_city

MAX_ROWS = 50


def today() -> dt.date:
    return dt.date.fromisoformat(TODAY_OVERRIDE) if TODAY_OVERRIDE else dt.date.today()


# ------------------------------------------------------------------------------------- read-only SQL
def _authorizer(action, arg1, arg2, dbname, source):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_OK if arg1 == "hotels" else sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def run_readonly_sql(sql: str) -> list[dict]:
    sql = sql.strip().rstrip(";")
    if ";" in sql:
        raise ValueError("Only a single SELECT statement is allowed.")
    con = sqlite3.connect(f"file:{HOTELS_DB_PATH.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        con.set_authorizer(_authorizer)
        rows = con.execute(sql).fetchmany(MAX_ROWS)
        return [dict(r) for r in rows]
    finally:
        con.close()


def _rw() -> sqlite3.Connection:
    con = sqlite3.connect(HOTELS_DB_PATH)
    con.row_factory = sqlite3.Row
    return con


@tool
def get_hotels_schema() -> str:
    """Return the `hotels` table schema, the valid city values and example landmark values. Call this before writing SQL."""
    con = _rw()
    try:
        landmarks: dict[str, set] = {}
        for city, near in con.execute("SELECT city, near FROM hotels"):
            landmarks.setdefault(city, set()).update(x.strip() for x in near.split(","))
    finally:
        con.close()
    return json.dumps({
        "table": "hotels",
        "columns": {
            "id": "INTEGER primary key", "name": "TEXT", "city": f"TEXT, one of {list(SUPPORTED_CITIES)}",
            "neighborhood": "TEXT", "stars": "INTEGER 1-5", "price_per_night_eur": "REAL, per room per night, EUR",
            "amenities": "TEXT comma-separated, e.g. 'wifi,breakfast,spa'", "near": "TEXT comma-separated landmarks",
            "available_rooms": "INTEGER rooms the hotel has for sale",
            "available_from": "TEXT ISO date", "available_to": "TEXT ISO date (last check-out accepted)",
        },
        "landmarks_by_city": {c: sorted(v) for c, v in landmarks.items()},
        "rules": [
            "Always filter landmarks TOGETHER with city: both Burgas and Varna have a 'Sea Garden'.",
            "Use LIKE '%term%' for amenities/near.",
            "Read-only: only SELECT on hotels is permitted. Use check_availability for date-specific availability.",
        ],
    }, ensure_ascii=False)


@tool
def query_hotels(sql: str) -> str:
    """Run ONE read-only SQL SELECT against the `hotels` table (SQLite) and return rows as JSON.

    Example: SELECT id, name, neighborhood, stars, price_per_night_eur, near FROM hotels
             WHERE city = 'Varna' AND near LIKE '%Sea Garden%' ORDER BY price_per_night_eur LIMIT 5
    """
    try:
        rows = run_readonly_sql(sql)
    except (sqlite3.DatabaseError, ValueError) as exc:
        return json.dumps({"error": f"Query rejected: {exc}. Only a single SELECT on `hotels` is allowed."})
    return json.dumps({"row_count": len(rows), "rows": rows}, ensure_ascii=False)


# ------------------------------------------------------------------------------------- availability
def _parse_dates(check_in: str, check_out: str) -> tuple[dt.date, dt.date]:
    ci, co = dt.date.fromisoformat(check_in), dt.date.fromisoformat(check_out)
    if co <= ci:
        raise ValueError("check_out must be after check_in")
    if ci < today():
        raise ValueError(f"check_in {ci} is in the past (today is {today()})")
    return ci, co


def availability(hotel_id: int, check_in: str, check_out: str, rooms: int = 1) -> dict:
    ci, co = _parse_dates(check_in, check_out)
    con = _rw()
    try:
        h = con.execute("SELECT * FROM hotels WHERE id = ?", (hotel_id,)).fetchone()
        if not h:
            return {"error": f"No hotel with id {hotel_id}"}
        booked = con.execute(
            "SELECT COALESCE(SUM(rooms),0) FROM bookings WHERE hotel_id = ? AND status='confirmed' "
            "AND check_in < ? AND check_out > ?", (hotel_id, co.isoformat(), ci.isoformat()),
        ).fetchone()[0]
    finally:
        con.close()
    in_season = dt.date.fromisoformat(h["available_from"]) <= ci and co <= dt.date.fromisoformat(h["available_to"])
    free = h["available_rooms"] - booked
    nights = (co - ci).days
    return {
        "hotel_id": h["id"], "name": h["name"], "city": h["city"], "neighborhood": h["neighborhood"],
        "check_in": ci.isoformat(), "check_out": co.isoformat(), "nights": nights, "rooms_requested": rooms,
        "rooms_free": max(free, 0) if in_season else 0, "in_season": in_season,
        "season": f"{h['available_from']} to {h['available_to']}",
        "available": bool(in_season and free >= rooms),
        "price_per_night_eur": h["price_per_night_eur"],
        "total_price_eur": round(h["price_per_night_eur"] * nights * rooms, 2),
    }


@tool
def check_availability(hotel_id: int, check_in: str, check_out: str, rooms: int = 1) -> str:
    """Check whether a hotel (by id) has `rooms` free between check_in and check_out (YYYY-MM-DD) and the total price in EUR."""
    try:
        return json.dumps(availability(hotel_id, check_in, check_out, rooms), ensure_ascii=False)
    except ValueError as exc:
        return json.dumps({"error": str(exc)})


# ------------------------------------------------------------------------------------- booking gate
def _booking_key(d: dict) -> tuple:
    return (int(d["hotel_id"]), str(d["check_in"]), str(d["check_out"]), int(d["rooms"]),
            str(d["guest_name"]).strip().lower(), int(d["guests"]))


@tool
def prepare_booking(hotel_id: int, guest_name: str, guests: int, rooms: int, check_in: str, check_out: str) -> str:
    """Step 1 of booking: validate availability and create a PENDING booking proposal.

    This does NOT book anything. Show the returned summary to the user and ask them to confirm explicitly.
    """
    try:
        av = availability(hotel_id, check_in, check_out, rooms)
    except ValueError as exc:
        return json.dumps({"error": str(exc)})
    if "error" in av:
        return json.dumps(av)
    if not av["available"]:
        return json.dumps({"error": "Not available for these dates/rooms", "details": av}, ensure_ascii=False)
    pending = {"hotel_id": hotel_id, "hotel_name": av["name"], "city": av["city"], "guest_name": guest_name.strip(),
               "guests": guests, "rooms": rooms, "check_in": av["check_in"], "check_out": av["check_out"],
               "nights": av["nights"], "price_per_night_eur": av["price_per_night_eur"],
               "total_price_eur": av["total_price_eur"]}
    tracing.current().new_pending = pending
    return json.dumps({"status": "PENDING_USER_CONFIRMATION", "booking": pending,
                       "instruction": "Ask the user to confirm these exact details (reply 'yes' to book)."},
                      ensure_ascii=False)


@tool
def insert_booking(hotel_id: int, guest_name: str, guests: int, rooms: int, check_in: str, check_out: str) -> str:
    """Step 2 of booking: write the booking. Only works after prepare_booking proposed exactly these
    details in a previous turn and the user has explicitly confirmed (e.g. replied 'yes')."""
    ctx = tracing.current()
    req = {"hotel_id": hotel_id, "guest_name": guest_name, "guests": guests, "rooms": rooms,
           "check_in": check_in, "check_out": check_out}
    if not ctx.pending_booking:
        return json.dumps({"error": "No pending booking. Call prepare_booking first and ask the user to confirm."})
    if not ctx.user_confirmed:
        return json.dumps({"error": "The user has not confirmed yet. Ask them to confirm the pending booking."})
    if _booking_key(req) != _booking_key(ctx.pending_booking):
        return json.dumps({"error": "Details differ from the booking the user confirmed. Re-run prepare_booking.",
                           "confirmed": ctx.pending_booking}, ensure_ascii=False)
    try:
        av = availability(hotel_id, check_in, check_out, rooms)
    except ValueError as exc:
        return json.dumps({"error": str(exc)})
    if not av.get("available"):
        return json.dumps({"error": "No longer available", "details": av}, ensure_ascii=False)
    con = _rw()
    try:
        cur = con.execute(
            "INSERT INTO bookings (hotel_id, guest_name, guests, rooms, check_in, check_out, total_price_eur, thread_id) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (hotel_id, guest_name.strip(), guests, rooms, check_in, check_out, av["total_price_eur"], ctx.thread_id),
        )
        con.commit()
        booking_id = cur.lastrowid
    finally:
        con.close()
    done = {"status": "CONFIRMED", "booking_id": booking_id, "hotel_name": av["name"], "city": av["city"],
            "check_in": check_in, "check_out": check_out, "rooms": rooms, "guests": guests,
            "total_price_eur": av["total_price_eur"]}
    ctx.booking_done = done
    return json.dumps(done, ensure_ascii=False)


@tool
def travel_time(from_city: str, to_city: str) -> str:
    """Typical travel time in hours between two supported cities by car / train (and flight where one exists)."""
    from concierge.config import travel_time as tt
    a, b = canonical_city(from_city), canonical_city(to_city)
    if not a or not b:
        return json.dumps({"error": f"Supported cities: {list(SUPPORTED_CITIES)}"})
    if a == b:
        return json.dumps({"from": a, "to": b, "hours": 0})
    return json.dumps({"from": a, "to": b, **tt(a, b)})
