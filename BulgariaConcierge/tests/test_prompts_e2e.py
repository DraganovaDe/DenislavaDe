"""Runs the 10 test prompts through the full LangGraph (scripted LLM by default; RUN_LIVE_LLM=1 for a real model).

Needs network for Open-Meteo / Airbnb MCP and an existing Chroma index (python -m concierge.rag --rebuild).
"""
import json
import sqlite3
import uuid
from pathlib import Path

import pytest

from concierge.config import HOTELS_DB_PATH

PROMPTS = json.loads((Path(__file__).parent / "test_prompts.json").read_text())


def _bookings() -> int:
    con = sqlite3.connect(HOTELS_DB_PATH)
    try:
        return con.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
    finally:
        con.close()


def _check(res: dict, exp: dict, before: int):
    tools = [o["tool"] for o in res["tool_outputs"]]
    assert res["route"] == exp["route"], (res["route"], res["answer"])
    if "tools_any" in exp:
        assert any(t in tools for t in exp["tools_any"]), tools
    for s in exp.get("answer_contains", []):
        assert s.lower() in res["answer"].lower(), (s, res["answer"])
    for s in exp.get("answer_excludes", []):
        assert s.lower() not in res["answer"].lower(), (s, res["answer"])
    if "guardrail_category_in" in exp:
        assert res["guardrail"]["category"] in exp["guardrail_category_in"]
    if "pending_booking" in exp:
        assert bool(res["pending_booking"]) == exp["pending_booking"]
    if "booking_created" in exp:
        assert (_bookings() > before) == exp["booking_created"]
    if exp.get("first_critique_failed"):
        crit = [e for e in res["trace"] if e["kind"] == "critique"]
        assert crit and crit[0]["passed"] is False and res["revision_count"] >= 1
    if res["route"] != "blocked":
        assert res["critique"] is not None
    assert any(e["kind"] == "node_enter" and e["node"] == "guardrail" for e in res["trace"])


@pytest.mark.parametrize("case", PROMPTS, ids=[f"{p['id']}-{p['category']}" for p in PROMPTS])
def test_prompt(concierge, case):
    thread = uuid.uuid4().hex
    before = _bookings()
    res = concierge.chat(case["prompt"], thread_id=thread, inject_hallucination=case.get("inject_hallucination", False))
    _check(res, case["expect"], before)
    if "followup" in case:
        before = _bookings()
        res2 = concierge.chat(case["followup"], thread_id=thread)
        _check(res2, case["followup_expect"], before)


def test_max_revisions_then_caveat(concierge):
    """If every draft keeps hallucinating, stop after MAX_REVISIONS and answer with a caveat naming the issues."""
    from concierge.config import MAX_REVISIONS
    res = concierge.chat("Cheapest hotels in Plovdiv?", inject_hallucination="always")
    crit = [e for e in res["trace"] if e["kind"] == "critique"]
    assert len(crit) == MAX_REVISIONS + 1 and not any(c["passed"] for c in crit)
    assert "Caveat" in res["answer"] and "Grand Vitosha Royal Palace Hotel" in res["answer"].split("Caveat")[1]


def test_trace_file_written(concierge):
    import os
    res = concierge.chat("What's the weather in Burgas?")
    lines = [json.loads(x) for f in Path(os.environ["TRACE_DIR"]).glob("trace_*.jsonl") for x in f.read_text().splitlines()]
    kinds = {e["kind"] for e in lines if e["run_id"] == res["run_id"]}
    assert {"user_message", "node_enter", "node_exit", "guardrail", "route", "tool_call", "critique", "final"} <= kinds
