"""Streamlit chat UI for the Bulgaria Travel Concierge.

    streamlit run app.py
"""
from __future__ import annotations

import json
import logging
import os
import uuid
from pathlib import Path

import streamlit as st

from concierge import config
from concierge.llm import llm_configured, set_llm_override

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
for noisy in ("httpx", "httpx2", "mcp", "chromadb", "sentence_transformers", "urllib3"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

st.set_page_config(page_title="Bulgaria Travel Concierge", page_icon="🇧🇬", layout="wide")

ROUTE_BADGE = {"info": ":blue-badge[ℹ️ Travel info]", "booking": ":violet-badge[🏨 Booking]",
               "plan": ":orange-badge[🗺️ Trip planner]", "blocked": ":red-badge[🛡️ Guardrail]"}
EXAMPLES = json.loads((Path(__file__).parent / "tests" / "test_prompts.json").read_text())


@st.cache_resource(show_spinner="Starting agents and MCP servers…")
def get_concierge(offline: bool):
    if offline:
        from tests.scripted_llm import ScriptedChatModel
        set_llm_override(ScriptedChatModel())
    from concierge.graph import Concierge
    return Concierge().setup()


def badges(res: dict) -> str:
    out = [ROUTE_BADGE.get(res.get("route"), f":gray-badge[{res.get('route')}]")]
    c = res.get("critique")
    if res.get("route") == "blocked":
        g = res.get("guardrail") or {}
        out.append(f":red-badge[{g.get('category', 'blocked')}]")
    elif c:
        rev = res.get("revision_count", 0)
        if c.get("pass"):
            out.append(":green-badge[✅ critique passed]" + (f" :gray-badge[{rev} revision(s)]" if rev else ""))
        else:
            out.append(f":red-badge[⚠️ critique failed after {rev} revision(s), answered with caveat]")
    return " ".join(out)


def render_trace(res: dict):
    trace = res.get("trace", [])
    with st.expander("🔍 Agent trace", expanded=False):
        flow = [e["node"] for e in trace if e["kind"] == "node_enter"]
        st.markdown("**Flow:** " + " → ".join(f"`{n}`" for n in flow))
        g = res.get("guardrail") or {}
        st.markdown(f"**Guardrail** ({g.get('layer')}): allowed=`{g.get('allowed')}`, category=`{g.get('category')}` — {g.get('reason')}")
        if g.get("cleaned_query"):
            st.caption(f"cleaned_query: {g['cleaned_query']}")
        r = next((e for e in trace if e["kind"] == "route"), None)
        if r:
            st.markdown(f"**Router** ({r['layer']}): `{r['route']}` — {r['reason']}")
        tools = [e for e in trace if e["kind"] == "tool_call"]
        if tools:
            st.markdown(f"**Tool calls ({len(tools)})**")
            for e in tools:
                icon = "✅" if e["ok"] else "❌"
                st.markdown(f"{icon} `{e['agent']}` → **{e['tool']}** `{json.dumps(e['args'], ensure_ascii=False)[:160]}` · {e['duration_ms']} ms")
                st.code(str(e["output"])[:600], language="json")
        for e in [e for e in trace if e["kind"] == "subagent_call"]:
            st.caption(f"supervisor → {e['subagent']}: {e['task'][:160]}")
        for i, e in enumerate([e for e in trace if e["kind"] == "critique"]):
            status = "✅ pass" if e["passed"] else "❌ fail"
            st.markdown(f"**Critique #{i + 1}**: {status} (LLM critic: {'yes' if e['llm_checked'] else 'deterministic only'})")
            for issue in e["issues"]:
                st.markdown(f"- {issue}")
        st.caption(f"run_id `{res.get('run_id')}` · full JSON trace in `{config.TRACE_DIR}`")


# ------------------------------------------------------------------------------------------- sidebar
with st.sidebar:
    st.title("🇧🇬 Bulgaria Concierge")
    st.caption("Sofia · Plovdiv · Stara Zagora · Burgas · Varna")
    offline_default = not llm_configured()
    offline = st.toggle("Offline demo model (no API key)", value=offline_default,
                        help="A scripted stand-in LLM that still calls the real tools. Turn off to use the model from .env.")
    if not offline and not llm_configured():
        st.error("No LLM configured. Set LLM_API_KEY (and LLM_BASE_URL / LLM_MODEL) in .env.")
        st.stop()
    concierge = get_concierge(offline)
    st.markdown(f"**Model:** `{'scripted (offline)' if offline else config.LLM_MODEL}`")
    for name, tools in concierge.mcp_tools.items():
        st.markdown(f"**MCP {name}:** {'🟢 ' + ', '.join(t.name for t in tools) if tools else '🔴 not available'}")
    st.divider()
    inject = st.toggle("🧪 Demo: inject a hallucination into the first draft",
                       help="Appends an invented hotel, price and temperature so you can watch the critic catch it.")
    if st.button("🆕 New conversation", use_container_width=True):
        st.session_state.clear()
        st.rerun()
    st.subheader("Try these")
    for ex in EXAMPLES:
        if st.button(f"{ex['id']}. {ex['prompt'][:60]}", key=f"ex{ex['id']}", help=ex["category"], use_container_width=True):
            st.session_state.queued = ex["prompt"]
            st.session_state.queued_inject = ex.get("inject_hallucination", False)

# ------------------------------------------------------------------------------------------- chat
st.session_state.setdefault("thread_id", uuid.uuid4().hex)
st.session_state.setdefault("history", [])

st.header("Your Bulgaria travel concierge")
st.caption("Guardrail → Router → Info / Booking / Planner agents → Critic. Every answer is checked against the tool data.")

for item in st.session_state.history:
    with st.chat_message(item["role"]):
        st.markdown(item["content"])
        if item.get("res"):
            st.markdown(badges(item["res"]))
            render_trace(item["res"])

prompt = st.chat_input("Ask about sights, weather, hotels, or plan a trip…")
inject_now = inject
if not prompt and st.session_state.get("queued"):
    prompt = st.session_state.pop("queued")
    inject_now = inject or st.session_state.pop("queued_inject", False)

if prompt:
    st.session_state.history.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        with st.spinner("Thinking — guardrail, routing, tools, critique…"):
            try:
                res = concierge.chat(prompt, thread_id=st.session_state.thread_id, inject_hallucination=inject_now)
            except Exception as exc:  # noqa: BLE001
                logging.exception("chat failed")
                res = {"answer": f"Sorry, something went wrong: `{exc}`", "route": "error", "trace": []}
        st.markdown(res["answer"])
        st.markdown(badges(res))
        render_trace(res)
        if res.get("pending_booking"):
            st.info("A booking is waiting for your confirmation. Reply **yes** to book or **no** to cancel.")
    st.session_state.history.append({"role": "assistant", "content": res["answer"], "res": res})
