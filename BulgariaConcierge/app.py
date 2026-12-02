"""Streamlit chat UI for the Bulgaria Travel Concierge.

    streamlit run app.py
"""
from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path

import streamlit as st

import ui_theme as theme
from concierge import config
from concierge.llm import set_llm_override

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
for noisy in ("httpx", "httpx2", "mcp", "chromadb", "sentence_transformers", "urllib3"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

st.set_page_config(page_title="Bulgaria Travel Concierge", page_icon="🌹", layout="wide")
st.html(theme.css())

USER_AVATAR, BOT_AVATAR = "🧳", "🌹"
ROUTE_BADGE = {"info": ":green-badge[ℹ️ Travel info]", "booking": ":violet-badge[🏨 Booking]",
               "plan": ":orange-badge[🗺️ Trip planner]", "blocked": ":red-badge[🛡️ Guardrail]"}
EXAMPLES = json.loads((Path(__file__).parent / "tests" / "test_prompts.json").read_text())


def use_model(offline: bool):
    """Guardrail, router and critic look the model up at call time, so set it for every request."""
    if offline:
        from tests.scripted_llm import ScriptedChatModel
        set_llm_override(ScriptedChatModel())
    else:
        set_llm_override(None)


@st.cache_resource(show_spinner="Waking up the agents and MCP servers…")
def get_concierge(offline: bool):
    use_model(offline)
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
            out.append(":green-badge[✅ fact-checked]" + (f" :gray-badge[🔁 {rev} revision(s)]" if rev else ""))
        else:
            out.append(f":red-badge[⚠️ partly unverified after {rev} revision(s)]")
    return " ".join(out)


def render_trace(res: dict):
    trace = res.get("trace", [])
    with st.expander("🔍 Agent trace: how this answer was made", expanded=False):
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


def queue(prompt: str, inject: bool = False):
    st.session_state.queued = prompt
    st.session_state.queued_inject = inject


# ------------------------------------------------------------------------------------------- sidebar
with st.sidebar:
    st.html(theme.sidebar_head())
    has_llm = bool(config.LLM_API_KEY or config.LLM_BASE_URL)
    offline = st.toggle("Offline demo model (no API key)", value=not has_llm,
                        help="A scripted stand-in LLM that still calls the real tools. Turn off to use the model from .env.")
    if not offline and not has_llm:
        st.error("No LLM configured. Set LLM_API_KEY (and LLM_BASE_URL / LLM_MODEL) in .env.")
        st.stop()
    concierge = get_concierge(offline)

    st.html(theme.side_title("Behind the scenes"))
    st.html(theme.status_line("🧠 Model", True, "scripted (offline)" if offline else config.LLM_MODEL))
    for name, tools in concierge.mcp_tools.items():
        label = {"weather": "⛅ Weather MCP", "airbnb": "🏡 Airbnb MCP"}.get(name, f"MCP {name}")
        st.html(theme.status_line(label, bool(tools), ", ".join(t.name for t in tools) or "not available"))

    st.html(theme.side_title("Playground"))
    inject = st.toggle("🧪 Inject a hallucination",
                       help="Appends an invented hotel, price and temperature to the first draft so you can watch the critic catch it.")
    if st.button("🆕 New conversation", use_container_width=True, type="primary"):
        st.session_state.clear()
        st.rerun()

    st.html(theme.side_title("Try these"))
    with st.container(key="examples"):
        for ex in EXAMPLES:
            if st.button(f"{ex['id']}. {ex['prompt'][:58]}", key=f"ex{ex['id']}", help=ex["category"], use_container_width=True):
                queue(ex["prompt"], ex.get("inject_hallucination", False))

# ------------------------------------------------------------------------------------------- main
st.session_state.setdefault("thread_id", uuid.uuid4().hex)
st.session_state.setdefault("history", [])
started = bool(st.session_state.history) or bool(st.session_state.get("queued"))

st.html(theme.hero(compact=started))

with st.container(key="cities"):
    cols = st.columns(len(theme.CITY_STYLE))
    for col, (city, (icon, slug, _, _, _)) in zip(cols, theme.CITY_STYLE.items()):
        with col:
            if st.button(f"{icon}  {city}", key=f"city_{slug}", use_container_width=True):
                queue(f"What are the must-see sights in {city}, and what's the weather like there right now?")

if not started:
    st.html(theme.welcome_card())

for item in st.session_state.history:
    with st.chat_message(item["role"], avatar=USER_AVATAR if item["role"] == "user" else BOT_AVATAR):
        st.markdown(item["content"])
        if item.get("res"):
            st.markdown(badges(item["res"]))
            render_trace(item["res"])

prompt = st.chat_input("Ask about sights, weather, hotels, or plan a trip… 🌹")
inject_now = inject
if not prompt and st.session_state.get("queued"):
    prompt = st.session_state.pop("queued")
    inject_now = inject or st.session_state.pop("queued_inject", False)

if prompt:
    st.session_state.history.append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar=USER_AVATAR):
        st.markdown(prompt)
    with st.chat_message("assistant", avatar=BOT_AVATAR):
        waiting = st.empty()
        waiting.html(theme.loader())
        try:
            use_model(offline)
            res = concierge.chat(prompt, thread_id=st.session_state.thread_id, inject_hallucination=inject_now)
        except Exception as exc:  # noqa: BLE001
            logging.exception("chat failed")
            res = {"answer": f"Sorry, something went wrong: `{exc}`", "route": "error", "trace": []}
        waiting.empty()
        st.markdown(res["answer"])
        st.markdown(badges(res))
        render_trace(res)
        if res.get("pending_booking"):
            st.info("🖊️ A booking is waiting for your confirmation. Reply **yes** to book or **no** to cancel.")
        booked = any(o.get("tool") == "insert_booking" and '"CONFIRMED"' in o.get("output", "")
                     for o in res.get("tool_outputs", []))
        if booked:
            st.html(theme.cheer())
    if booked:
        st.html(theme.confetti())
    st.session_state.history.append({"role": "assistant", "content": res["answer"], "res": res})
