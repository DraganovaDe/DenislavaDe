"""Create and seed the SQLite hotel database (fictional hotels, realistic neighbourhoods).

Modelled on the Hawaii `hotels` table (hotel_id, hotel_name, town, available_rooms, price_per_room),
extended with the columns the Bulgaria concierge needs, plus a `bookings` table.

Run:  python -m concierge.hotels_db  [--force]
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

from concierge.config import HOTELS_DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS hotels (
    id                  INTEGER PRIMARY KEY,
    name                TEXT    NOT NULL,
    city                TEXT    NOT NULL CHECK (city IN ('Sofia','Plovdiv','Stara Zagora','Burgas','Varna')),
    neighborhood        TEXT    NOT NULL,
    stars               INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5),
    price_per_night_eur REAL    NOT NULL CHECK (price_per_night_eur > 0),
    amenities           TEXT    NOT NULL,   -- comma-separated
    near                TEXT    NOT NULL,   -- comma-separated landmarks (always interpret together with city)
    available_rooms     INTEGER NOT NULL CHECK (available_rooms >= 0),
    available_from      TEXT    NOT NULL,   -- ISO date, first night the hotel takes bookings
    available_to        TEXT    NOT NULL    -- ISO date, last check-out date accepted
);
CREATE TABLE IF NOT EXISTS bookings (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    hotel_id         INTEGER NOT NULL REFERENCES hotels(id),
    guest_name       TEXT    NOT NULL,
    guests           INTEGER NOT NULL CHECK (guests >= 1),
    rooms            INTEGER NOT NULL CHECK (rooms >= 1),
    check_in         TEXT    NOT NULL,
    check_out        TEXT    NOT NULL,
    total_price_eur  REAL    NOT NULL,
    status           TEXT    NOT NULL DEFAULT 'confirmed',
    thread_id        TEXT,
    created_at       TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_hotels_city ON hotels(city);
CREATE INDEX IF NOT EXISTS idx_bookings_hotel ON bookings(hotel_id, check_in, check_out);
"""

YEAR_ROUND = ("2026-12-01", "2027-12-31")
SUMMER = ("2027-05-01", "2027-10-15")
LONG_SEASON = ("2027-03-15", "2027-11-15")

# (name, city, neighborhood, stars, price, amenities, near, rooms, (from, to))
HOTELS = [
    # ---------------------------------------------------------------- Sofia
    ("Vitosha Boulevard Boutique", "Sofia", "Center", 4, 128, "wifi,breakfast,air conditioning,bar", "Vitosha Blvd,NDK,Alexander Nevsky Cathedral", 6, YEAR_ROUND),
    ("Serdika Heritage Hotel", "Sofia", "Center", 5, 215, "wifi,breakfast,spa,gym,restaurant,parking", "Serdika ruins,Banya Bashi Mosque,Vitosha Blvd", 8, YEAR_ROUND),
    ("Lozenets Garden Residence", "Sofia", "Lozenets", 4, 96, "wifi,breakfast,garden,parking", "South Park,NDK", 5, YEAR_ROUND),
    ("Oborishte Art Rooms", "Sofia", "Oborishte", 3, 74, "wifi,air conditioning,kitchenette", "Alexander Nevsky Cathedral,Doctor's Garden", 4, YEAR_ROUND),
    ("Mount Vitosha Lodge", "Sofia", "Boyana", 4, 112, "wifi,breakfast,restaurant,parking,hiking desk", "Boyana Church,Vitosha Nature Park", 7, YEAR_ROUND),
    ("Lions Bridge Hostel & Rooms", "Sofia", "Center-North", 2, 32, "wifi,shared kitchen,lockers", "Lions Bridge,Central Railway Station,Women's Market", 10, YEAR_ROUND),
    ("Doctor's Garden Inn", "Sofia", "Center", 3, 82, "wifi,breakfast,air conditioning", "Doctor's Garden,National Assembly,Alexander Nevsky Cathedral", 3, YEAR_ROUND),
    ("NDK Panorama Hotel", "Sofia", "Lozenets", 4, 139, "wifi,breakfast,rooftop bar,gym", "NDK,Vitosha Blvd,South Park", 9, YEAR_ROUND),
    ("Studentski Grad Budget Stay", "Sofia", "Studentski Grad", 2, 41, "wifi,parking", "Business Park Sofia,Borisova Gradina", 6, YEAR_ROUND),
    ("Borisova Gradina Suites", "Sofia", "Iztok", 5, 245, "wifi,breakfast,spa,pool,restaurant,parking", "Borisova Gradina,Vasil Levski Stadium", 5, YEAR_ROUND),
    # ---------------------------------------------------------------- Plovdiv
    ("Old Town Hilltop Guesthouse", "Plovdiv", "Old Town", 3, 78, "wifi,breakfast,terrace", "Old Town,Ancient Theatre,Nebet Tepe", 4, YEAR_ROUND),
    ("Kapana Creative Hotel", "Plovdiv", "Kapana", 4, 105, "wifi,breakfast,bar,air conditioning", "Kapana,Main Street,Roman Stadium", 7, YEAR_ROUND),
    ("Philippopolis Grand", "Plovdiv", "Center", 5, 189, "wifi,breakfast,spa,pool,restaurant,parking", "Roman Stadium,Main Street,Tsar Simeon Garden", 9, YEAR_ROUND),
    ("Nebet Tepe Rooms", "Plovdiv", "Old Town", 2, 46, "wifi,shared kitchen", "Nebet Tepe,Old Town", 5, YEAR_ROUND),
    ("Maritsa Riverside Hotel", "Plovdiv", "Maritsa North Bank", 4, 92, "wifi,breakfast,parking,gym", "Maritsa River,Rowing Canal", 8, YEAR_ROUND),
    ("Ancient Theatre View Inn", "Plovdiv", "Old Town", 4, 124, "wifi,breakfast,terrace,air conditioning", "Ancient Theatre,Old Town,Kapana", 3, YEAR_ROUND),
    ("Tsar Simeon Garden Hotel", "Plovdiv", "Center", 3, 69, "wifi,breakfast", "Tsar Simeon Garden,Singing Fountains,Main Street", 6, YEAR_ROUND),
    ("Rowing Canal Sport Hotel", "Plovdiv", "Zapaden", 3, 58, "wifi,parking,gym,pool", "Rowing Canal,Plovdiv Zoo", 10, YEAR_ROUND),
    ("Trimontium Hostel", "Plovdiv", "Center", 1, 24, "wifi,lockers,shared kitchen", "Main Street,Kapana", 12, YEAR_ROUND),
    ("Bunardzhika Hill Residence", "Plovdiv", "Bunardzhika", 4, 99, "wifi,breakfast,parking,garden", "Bunardzhika Hill (Alyosha),Kapana", 5, YEAR_ROUND),
    # ---------------------------------------------------------------- Stara Zagora
    ("Augusta Trayana Hotel", "Stara Zagora", "Center", 4, 88, "wifi,breakfast,restaurant,parking", "Augusta Trayana Forum,Stara Zagora Opera", 7, YEAR_ROUND),
    ("Ayazmo Park Lodge", "Stara Zagora", "Ayazmo", 4, 79, "wifi,breakfast,garden,parking", "Ayazmo Park,Stara Zagora Zoo", 5, YEAR_ROUND),
    ("Linden Avenue Rooms", "Stara Zagora", "Center", 3, 54, "wifi,air conditioning", "Tsar Simeon Veliki Blvd,Regional History Museum", 4, YEAR_ROUND),
    ("Neolithic Dwellings Guesthouse", "Stara Zagora", "Kazanski", 2, 38, "wifi,parking,shared kitchen", "Neolithic Dwellings Museum,Regional Hospital", 6, YEAR_ROUND),
    ("Opera Square Boutique", "Stara Zagora", "Center", 4, 96, "wifi,breakfast,bar", "Stara Zagora Opera,Augusta Trayana Forum,Eski Mosque", 3, YEAR_ROUND),
    ("Thracian Valley Spa Hotel", "Stara Zagora", "Starozagorski Bani", 5, 152, "wifi,breakfast,spa,mineral pool,restaurant,parking", "Starozagorski Mineral Baths", 8, YEAR_ROUND),
    ("Station Square Hotel", "Stara Zagora", "Railway Station", 2, 42, "wifi,parking", "Central Railway Station,Bus Station", 9, YEAR_ROUND),
    ("Bedechka Riverside Inn", "Stara Zagora", "Zheleznik", 3, 61, "wifi,breakfast,parking,terrace", "Bedechka River,Metropolitan Church", 5, YEAR_ROUND),
    ("Geo Milev House", "Stara Zagora", "Center", 3, 66, "wifi,breakfast,library", "Geo Milev House Museum,Augusta Trayana Forum", 2, YEAR_ROUND),
    ("Samara Flag Hotel", "Stara Zagora", "Samara", 3, 57, "wifi,breakfast,parking", "Defenders of Stara Zagora Memorial,Ayazmo Park", 6, YEAR_ROUND),
    # ---------------------------------------------------------------- Burgas
    ("Burgas Sea Garden Hotel", "Burgas", "Center", 4, 118, "wifi,breakfast,restaurant,sea view,air conditioning", "Sea Garden,Burgas Beach,Bridge Pier", 8, LONG_SEASON),
    ("Bridge Pier Suites", "Burgas", "Center", 5, 196, "wifi,breakfast,spa,sea view,restaurant,parking", "Bridge Pier,Sea Garden,Aleksandrovska Street", 5, LONG_SEASON),
    ("Aleksandrovska Street Rooms", "Burgas", "Center", 3, 64, "wifi,air conditioning", "Aleksandrovska Street,Troikata Square,Sea Garden", 4, YEAR_ROUND),
    ("Atanasovsko Lake Eco Lodge", "Burgas", "Atanasovsko Lake", 3, 72, "wifi,breakfast,parking,birdwatching tours", "Atanasovsko Lake,Burgas Salt Pans", 6, LONG_SEASON),
    ("Sarafovo Beach Hotel", "Burgas", "Sarafovo", 4, 109, "wifi,breakfast,pool,beach access,parking", "Sarafovo Beach,Burgas Airport", 9, SUMMER),
    ("Kraimorie Fisherman's Inn", "Burgas", "Kraimorie", 2, 49, "wifi,parking,terrace", "Kraimorie Bay,Poda Protected Area", 5, SUMMER),
    ("Troikata Square Hotel", "Burgas", "Center", 3, 78, "wifi,breakfast,bar", "Troikata Square,Burgas Opera,Sea Garden", 7, YEAR_ROUND),
    ("Lazur Business Hotel", "Burgas", "Lazur", 4, 98, "wifi,breakfast,gym,parking,meeting rooms", "Lazur Park,Burgas Central Station", 10, YEAR_ROUND),
    ("St. Anastasia Island View", "Burgas", "Port", 3, 83, "wifi,sea view,air conditioning", "Port of Burgas,St. Anastasia Island boat,Sea Garden", 3, LONG_SEASON),
    ("Vaya Lake Hostel", "Burgas", "Meden Rudnik", 1, 22, "wifi,shared kitchen,lockers", "Burgas Lake (Vaya),Burgas Bus Station West", 12, YEAR_ROUND),
    # ---------------------------------------------------------------- Varna
    ("Varna Sea Garden Palace", "Varna", "Center", 5, 229, "wifi,breakfast,spa,pool,sea view,restaurant,parking", "Sea Garden,Varna Beach,Dolphinarium", 6, LONG_SEASON),
    ("Cathedral Square Hotel", "Varna", "Center", 4, 112, "wifi,breakfast,bar,air conditioning", "Cathedral of the Assumption,Knyaz Boris I Blvd", 7, YEAR_ROUND),
    ("Roman Baths Boutique", "Varna", "Grutska Mahala", 4, 104, "wifi,breakfast,terrace", "Roman Baths,Archaeological Museum,Cathedral of the Assumption", 4, YEAR_ROUND),
    ("Golden Sands Beach Resort", "Varna", "Golden Sands", 4, 165, "wifi,all inclusive,pool,beach access,spa,parking", "Golden Sands,Aladzha Monastery", 15, SUMMER),
    ("Golden Sands Budget Inn", "Varna", "Golden Sands", 2, 58, "wifi,pool,air conditioning", "Golden Sands,Golden Sands Nature Park", 8, SUMMER),
    ("St. Constantine Spa Retreat", "Varna", "St. Constantine and Helena", 5, 205, "wifi,breakfast,spa,mineral pool,beach access,restaurant", "St. Constantine and Helena resort,Euxinograd", 7, LONG_SEASON),
    ("Asparuhov Bridge Hotel", "Varna", "Asparuhovo", 3, 62, "wifi,parking,breakfast", "Asparuhov Bridge,Asparuhovo Beach", 6, YEAR_ROUND),
    ("Primorski Park Rooms", "Varna", "Center", 3, 71, "wifi,air conditioning,kitchenette", "Sea Garden,Primorski Blvd,Varna Beach", 5, LONG_SEASON),
    ("Port Varna Hostel", "Varna", "Port", 1, 25, "wifi,shared kitchen,lockers", "Port of Varna,Varna Railway Station", 12, YEAR_ROUND),
    ("Euxinograd Vineyard Hotel", "Varna", "Galata", 4, 134, "wifi,breakfast,wine tasting,parking,restaurant", "Euxinograd Palace,Galata Beach", 5, LONG_SEASON),
]


def build_db(path: Path = HOTELS_DB_PATH, force: bool = False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if force and path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    try:
        con.executescript(SCHEMA)
        if con.execute("SELECT COUNT(*) FROM hotels").fetchone()[0] == 0:
            con.executemany(
                "INSERT INTO hotels (name, city, neighborhood, stars, price_per_night_eur, amenities, near, "
                "available_rooms, available_from, available_to) VALUES (?,?,?,?,?,?,?,?,?,?)",
                [(n, c, nb, s, p, a, near, r, f, t) for (n, c, nb, s, p, a, near, r, (f, t)) in HOTELS],
            )
        con.commit()
    finally:
        con.close()
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="drop and recreate the database")
    args = ap.parse_args()
    p = build_db(force=args.force)
    con = sqlite3.connect(p)
    for city, n, lo, hi in con.execute(
        "SELECT city, COUNT(*), MIN(price_per_night_eur), MAX(price_per_night_eur) FROM hotels GROUP BY city"
    ):
        print(f"{city:13s} {n:2d} hotels  EUR {lo:.0f}-{hi:.0f}")
    print(f"Database ready at {p}")
