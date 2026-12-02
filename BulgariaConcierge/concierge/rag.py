"""WikiVoyage RAG: scrape -> split by section -> embed -> Chroma (metadata: city, section, subsection).

Run:  python -m concierge.rag --rebuild      (scrapes the 6 pages and rebuilds the index)
      python -m concierge.rag --query "best food in Kapana" --city Plovdiv
"""
from __future__ import annotations

import argparse
import json
import logging
import re
from functools import lru_cache

import requests
from bs4 import BeautifulSoup
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from concierge.config import (
    CHROMA_COLLECTION, CHROMA_DIR, COUNTRY_PAGE, EMBEDDING_MODEL, RAW_PAGES_DIR, SUPPORTED_CITIES,
)

log = logging.getLogger("concierge.rag")

HEADERS = {"User-Agent": "BulgariaConciergeBot/1.0 (educational travel assistant)"}
# Canonical WikiVoyage sections we keep (others such as "Connect" or "Go next" are kept too, under their name).
CORE_SECTIONS = ["Understand", "Get in", "Get around", "See", "Do", "Buy", "Eat", "Drink", "Sleep",
                 "Stay safe", "Stay healthy", "Respect", "Talk", "Money", "Connect", "Cope", "Go next"]
SKIP_SECTIONS = {"Contents", "References", "See also", "Notes"}


def page_titles() -> dict[str, str]:
    """{city_label: wikivoyage_title} for the 5 cities + the country page."""
    titles = {c: meta["wikivoyage"] for c, meta in SUPPORTED_CITIES.items()}
    titles["Bulgaria"] = COUNTRY_PAGE
    return titles


# ----------------------------------------------------------------------------- scraping
def fetch_page(title: str, use_cache: bool = True) -> str:
    RAW_PAGES_DIR.mkdir(parents=True, exist_ok=True)
    cache = RAW_PAGES_DIR / f"{title}.html"
    if use_cache and cache.exists():
        return cache.read_text(encoding="utf-8")
    url = f"https://en.wikivoyage.org/wiki/{title}"
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    cache.write_text(resp.text, encoding="utf-8")
    return resp.text


def _clean(text: str) -> str:
    text = re.sub(r"\[edit\]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def parse_sections(html: str, city: str, title: str) -> list[Document]:
    """Walk the article in document order and group paragraphs/listings by (h2 section, h3 subsection)."""
    soup = BeautifulSoup(html, "html.parser")
    outputs = soup.select("div.mw-parser-output")
    content = outputs[-1] if outputs else soup
    for bad in content.select("table, .mw-editsection, .navbox, style, script, .noprint, .mw-kartographer-maplink"):
        bad.decompose()

    section, subsection = "Introduction", ""
    buckets: dict[tuple[str, str], list[str]] = {}
    for el in content.find_all(["h2", "h3", "p", "li", "dd"]):
        if el.name == "h2":
            section, subsection = _clean(el.get_text()), ""
            continue
        if el.name == "h3":
            subsection = _clean(el.get_text())
            continue
        if el.name == "li" and el.find_parent("li") is not None:
            continue  # nested list item: already included in its parent
        txt = _clean(el.get_text(" "))
        if len(txt) < 25 or section in SKIP_SECTIONS:
            continue
        buckets.setdefault((section, subsection), []).append(txt)

    url = f"https://en.wikivoyage.org/wiki/{title}"
    docs = []
    for (sec, sub), parts in buckets.items():
        docs.append(Document(
            page_content="\n".join(parts),
            metadata={"city": city, "section": sec, "subsection": sub, "source": url},
        ))
    return docs


def load_documents(use_cache: bool = True) -> list[Document]:
    docs: list[Document] = []
    for city, title in page_titles().items():
        html = fetch_page(title, use_cache=use_cache)
        page_docs = parse_sections(html, city, title)
        log.info("Parsed %s: %d sections", title, len(page_docs))
        docs.extend(page_docs)
    return docs


def chunk_documents(docs: list[Document], chunk_size: int = 1000, overlap: int = 120) -> list[Document]:
    """Split inside each section only (never across sections) and prefix a header for better embeddings."""
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=overlap)
    chunks: list[Document] = []
    for d in docs:
        header = f"[{d.metadata['city']} | {d.metadata['section']}"
        header += f" > {d.metadata['subsection']}]" if d.metadata["subsection"] else "]"
        for i, piece in enumerate(splitter.split_text(d.page_content)):
            chunks.append(Document(page_content=f"{header}\n{piece}", metadata={**d.metadata, "chunk": i}))
    return chunks


# ----------------------------------------------------------------------------- vector store
@lru_cache(maxsize=1)
def get_embeddings():
    from langchain_huggingface import HuggingFaceEmbeddings
    return HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL,
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )


def build_index(rebuild: bool = False, use_cache: bool = True):
    import chromadb
    from langchain_chroma import Chroma

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    if rebuild:
        try:
            client.delete_collection(CHROMA_COLLECTION)
        except Exception:  # noqa: BLE001 - collection may not exist
            pass
    docs = chunk_documents(load_documents(use_cache=use_cache))
    store = Chroma(client=client, collection_name=CHROMA_COLLECTION, embedding_function=get_embeddings())
    ids = [f"{d.metadata['city']}|{d.metadata['section']}|{d.metadata['subsection']}|{d.metadata['chunk']}" for d in docs]
    store.add_documents(docs, ids=ids)
    log.info("Indexed %d chunks into %s", len(docs), CHROMA_COLLECTION)
    return store


@lru_cache(maxsize=1)
def get_store():
    import chromadb
    from langchain_chroma import Chroma

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    names = [c.name for c in client.list_collections()]
    if CHROMA_COLLECTION not in names or client.get_collection(CHROMA_COLLECTION).count() == 0:
        log.warning("Collection %s missing - building it now", CHROMA_COLLECTION)
        return build_index(rebuild=True)
    return Chroma(client=client, collection_name=CHROMA_COLLECTION, embedding_function=get_embeddings())


def normalize_section(section: str | None) -> str | None:
    if not section:
        return None
    s = section.strip().lower()
    for core in CORE_SECTIONS:
        if core.lower() == s:
            return core
    aliases = {"food": "Eat", "restaurants": "Eat", "bars": "Drink", "nightlife": "Drink",
               "hotels": "Sleep", "accommodation": "Sleep", "sights": "See", "attractions": "See",
               "activities": "Do", "transport": "Get around", "getting there": "Get in", "safety": "Stay safe",
               "shopping": "Buy"}
    return aliases.get(s)


def search(query: str, city: str | None = None, section: str | None = None, k: int = 5) -> list[dict]:
    """Similarity search with optional metadata filters. Returns plain dicts (easy to log / critique)."""
    store = get_store()
    filters = []
    if city:
        filters.append({"city": city})
    sec = normalize_section(section)
    if sec:
        filters.append({"section": sec})
    where = None if not filters else (filters[0] if len(filters) == 1 else {"$and": filters})
    hits = store.similarity_search_with_relevance_scores(query, k=k, filter=where)
    if not hits and sec:  # section filter too strict -> retry with city only
        return search(query, city=city, section=None, k=k)
    return [
        {"city": d.metadata["city"], "section": d.metadata["section"], "subsection": d.metadata.get("subsection", ""),
         "source": d.metadata.get("source"), "score": round(float(score), 3), "text": d.page_content}
        for d, score in hits
    ]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--refetch", action="store_true", help="ignore the cached HTML and download again")
    ap.add_argument("--query")
    ap.add_argument("--city")
    ap.add_argument("--section")
    a = ap.parse_args()
    if a.rebuild:
        build_index(rebuild=True, use_cache=not a.refetch)
    if a.query:
        for h in search(a.query, a.city, a.section, k=4):
            print(json.dumps({k: v for k, v in h.items() if k != "text"}), "\n   ", h["text"][:220].replace("\n", " "))
