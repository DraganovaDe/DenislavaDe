"""RAG tool over the WikiVoyage index."""
from __future__ import annotations

import json

from langchain_core.tools import tool

from concierge import rag
from concierge.config import canonical_city


@tool
def search_travel_info(query: str, city: str | None = None, section: str | None = None) -> str:
    """Search WikiVoyage travel guides for Bulgaria.

    city: one of Sofia, Plovdiv, Stara Zagora, Burgas, Varna, or "Bulgaria" for country-level info
          (transport, currency, safety, etiquette). Omit to search everything.
    section: optional WikiVoyage section: See, Do, Eat, Drink, Sleep, Get in, Get around, Buy, Stay safe,
             Understand, Respect, Talk, Go next.
    """
    c = "Bulgaria" if (city or "").strip().lower() == "bulgaria" else canonical_city(city)
    if city and not c:
        return json.dumps({"error": f"'{city}' is not covered. Use Sofia, Plovdiv, Stara Zagora, Burgas, Varna or Bulgaria."})
    hits = rag.search(query, city=c, section=section, k=5)
    return json.dumps([{"city": h["city"], "section": h["section"], "subsection": h["subsection"],
                        "source": h["source"], "text": h["text"]} for h in hits], ensure_ascii=False)
