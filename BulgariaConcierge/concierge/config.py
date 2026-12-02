"""Static configuration: supported cities, coordinates, travel times, paths, env settings."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)

os.environ.setdefault("USER_AGENT", "BulgariaConciergeBot/1.0")
# Chroma telemetry is noisy in logs and not needed.
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")  # plain-HTTP downloads work better behind proxies
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

# --------------------------------------------------------------------------- cities
SUPPORTED_CITIES: dict[str, dict] = {
    "Sofia":        {"lat": 42.6977, "lon": 23.3219, "wikivoyage": "Sofia"},
    "Plovdiv":      {"lat": 42.1354, "lon": 24.7453, "wikivoyage": "Plovdiv"},
    "Stara Zagora": {"lat": 42.4258, "lon": 25.6345, "wikivoyage": "Stara_Zagora"},
    "Burgas":       {"lat": 42.5048, "lon": 27.4626, "wikivoyage": "Burgas"},
    "Varna":        {"lat": 43.2141, "lon": 27.9147, "wikivoyage": "Varna"},
}
COUNTRY_PAGE = "Bulgaria"

# Alternative spellings the user might type -> canonical name.
CITY_ALIASES: dict[str, str] = {
    "sofia": "Sofia", "sofiya": "Sofia", "софия": "Sofia",
    "plovdiv": "Plovdiv", "пловдив": "Plovdiv",
    "stara zagora": "Stara Zagora", "stara-zagora": "Stara Zagora", "starazagora": "Stara Zagora",
    "стара загора": "Stara Zagora",
    "burgas": "Burgas", "bourgas": "Burgas", "бургас": "Burgas",
    "varna": "Varna", "варна": "Varna",
}

# Places that are NOT supported -> closest supported city (by road).
OUT_OF_SCOPE_CLOSEST: dict[str, str] = {
    "veliko tarnovo": "Stara Zagora", "veliko turnovo": "Stara Zagora", "tarnovo": "Stara Zagora",
    "bansko": "Sofia", "borovets": "Sofia", "rila": "Sofia", "rila monastery": "Sofia",
    "blagoevgrad": "Sofia", "pernik": "Sofia", "vidin": "Sofia", "montana": "Sofia",
    "pleven": "Sofia", "vratsa": "Sofia", "samokov": "Sofia", "melnik": "Sofia", "sandanski": "Sofia",
    "koprivshtitsa": "Plovdiv", "pamporovo": "Plovdiv", "smolyan": "Plovdiv", "asenovgrad": "Plovdiv",
    "kardzhali": "Plovdiv", "pazardzhik": "Plovdiv", "velingrad": "Plovdiv", "bachkovo": "Plovdiv",
    "hisarya": "Plovdiv", "karlovo": "Plovdiv",
    "kazanlak": "Stara Zagora", "haskovo": "Stara Zagora", "sliven": "Stara Zagora",
    "gabrovo": "Stara Zagora", "shipka": "Stara Zagora", "dimitrovgrad": "Stara Zagora",
    "nessebar": "Burgas", "nesebar": "Burgas", "sozopol": "Burgas", "pomorie": "Burgas",
    "sunny beach": "Burgas", "primorsko": "Burgas", "tsarevo": "Burgas", "yambol": "Burgas",
    "aytos": "Burgas", "obzor": "Burgas", "sveti vlas": "Burgas",
    "balchik": "Varna", "albena": "Varna", "kavarna": "Varna", "dobrich": "Varna", "shumen": "Varna",
    "ruse": "Varna", "rousse": "Varna", "silistra": "Varna", "targovishte": "Varna", "razgrad": "Varna",
    "byala": "Varna",
}

# Places outside Bulgaria that commonly show up -> rule-based block (the LLM guardrail covers the rest).
FOREIGN_PLACES = {
    "athens", "thessaloniki", "istanbul", "bucharest", "belgrade", "skopje", "budapest", "vienna",
    "paris", "london", "rome", "berlin", "madrid", "barcelona", "prague", "new york", "tokyo",
    "dubai", "greece", "turkey", "romania", "serbia", "north macedonia", "croatia", "hawaii",
}

# Landmarks that exist in exactly one supported city (used by the critic).
# "Sea Garden" exists in BOTH Burgas and Varna, so it is intentionally absent here.
UNIQUE_LANDMARK_CITY: dict[str, str] = {
    "vitosha blvd": "Sofia", "vitosha boulevard": "Sofia", "alexander nevsky": "Sofia",
    "nevsky cathedral": "Sofia", "serdika": "Sofia", "nk complex": "Sofia", "ndk": "Sofia",
    "old town": "Plovdiv", "kapana": "Plovdiv", "ancient theatre": "Plovdiv",
    "roman stadium": "Plovdiv", "ancient stadium": "Plovdiv", "main street plovdiv": "Plovdiv",
    "augusta trayana": "Stara Zagora", "ayazmo park": "Stara Zagora", "ayazmoto": "Stara Zagora",
    "neolithic dwellings": "Stara Zagora",
    "atanasovsko lake": "Burgas", "burgas lakes": "Burgas", "st. anastasia island": "Burgas",
    "golden sands": "Varna", "cathedral of the assumption": "Varna", "dormition cathedral": "Varna",
    "roman baths": "Varna", "st. constantine and helena": "Varna", "aladzha monastery": "Varna",
}
SHARED_LANDMARKS = {"sea garden": ["Burgas", "Varna"]}

# Typical door-to-door travel times in hours (car/train). Flight only where it exists.
TRAVEL_TIMES: dict[frozenset, dict] = {
    frozenset({"Sofia", "Plovdiv"}):        {"car": 2.0, "train": 2.5, "note": "A1 Trakia motorway; frequent trains/buses"},
    frozenset({"Plovdiv", "Stara Zagora"}): {"car": 1.5, "train": 1.75, "note": "A1 motorway"},
    frozenset({"Stara Zagora", "Burgas"}):  {"car": 2.0, "train": 2.5, "note": "A1 motorway to the coast"},
    frozenset({"Burgas", "Varna"}):         {"car": 2.0, "train": 2.5, "note": "Coastal road E87 / bus is common"},
    frozenset({"Sofia", "Varna"}):          {"car": 5.5, "train": 6.5, "flight": 1.0, "note": "Hemus motorway or ~1h flight SOF-VAR"},
    frozenset({"Sofia", "Burgas"}):         {"car": 4.5, "train": 6.0, "flight": 1.0, "note": "A1 Trakia motorway or ~1h flight SOF-BOJ"},
    frozenset({"Sofia", "Stara Zagora"}):   {"car": 3.0, "train": 4.0, "note": "A1 Trakia motorway"},
    frozenset({"Plovdiv", "Burgas"}):       {"car": 3.0, "train": 4.0, "note": "A1 motorway"},
    frozenset({"Plovdiv", "Varna"}):        {"car": 4.5, "train": 6.0, "note": "via Stara Zagora/Burgas or Veliko Tarnovo"},
    frozenset({"Stara Zagora", "Varna"}):   {"car": 3.5, "train": 5.0, "note": "via Burgas or Sliven/Shumen"},
}
MAX_TRAVEL_HOURS_PER_DAY = 7.0

# --------------------------------------------------------------------------- paths
DATA_DIR = PROJECT_ROOT / "data"
HOTELS_DB_PATH = Path(os.getenv("HOTELS_DB_PATH", DATA_DIR / "bulgaria_hotels.db"))
CHROMA_DIR = Path(os.getenv("CHROMA_DIR", DATA_DIR / "chroma"))
CHROMA_COLLECTION = "bulgaria_wikivoyage"
RAW_PAGES_DIR = DATA_DIR / "wikivoyage_raw"
TRACE_DIR = Path(os.getenv("TRACE_DIR", PROJECT_ROOT / "traces"))

# --------------------------------------------------------------------------- models
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
LLM_BASE_URL = os.getenv("LLM_BASE_URL") or None          # e.g. a vLLM / Ollama OpenAI-compatible URL
LLM_API_KEY = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.2"))
CRITIC_MODEL = os.getenv("CRITIC_MODEL", LLM_MODEL)
# vLLM "enable_thinking" style kwargs (as in the Hawaii notebooks); set LLM_DISABLE_THINKING=1 to send them.
LLM_DISABLE_THINKING = os.getenv("LLM_DISABLE_THINKING", "0") == "1"
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")

# --------------------------------------------------------------------------- MCP
AIRBNB_ENABLED = os.getenv("AIRBNB_MCP_ENABLED", "1") == "1"
# Airbnb's robots.txt disallows search; the server respects it by default.
# Only set this to 1 if you have decided that is acceptable for your use.
AIRBNB_IGNORE_ROBOTS = os.getenv("AIRBNB_IGNORE_ROBOTS_TXT", "0") == "1"

MAX_REVISIONS = int(os.getenv("MAX_REVISIONS", "2"))
TODAY_OVERRIDE = os.getenv("CONCIERGE_TODAY")  # ISO date, for reproducible demos/tests


def canonical_city(name: str | None) -> str | None:
    if not name:
        return None
    key = name.strip().lower()
    if key in CITY_ALIASES:
        return CITY_ALIASES[key]
    for c in SUPPORTED_CITIES:
        if c.lower() == key:
            return c
    return None


def travel_time(a: str, b: str) -> dict | None:
    ca, cb = canonical_city(a), canonical_city(b)
    if not ca or not cb or ca == cb:
        return None
    return TRAVEL_TIMES.get(frozenset({ca, cb}))
