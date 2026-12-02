"""LangGraph state graph:

    START -> guardrail --blocked--> blocked_response -> END
                 |allowed
               router --info----> travel_info_agent --\\
                      --booking-> booking_agent -------+--> critic --pass--> finalize -> END
                      --plan----> supervisor ---------/        |fail & revisions < MAX -> back to the same agent
                                                                |fail & revisions = MAX -> finalize (with caveat)
"""
from __future__ import annotations

import asyncio
import logging
import threading
import uuid
from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from concierge import critic as critic_mod
from concierge import guardrail as guard
from concierge import router as router_mod
from concierge import tracing
from concierge.agents import build_agents
from concierge.config import MAX_REVISIONS
from concierge.mcp_client import load_mcp_tools

log = logging.getLogger("concierge.graph")

AGENT_NODE = {"info": "travel_info_agent", "booking": "booking_agent", "plan": "supervisor"}
HISTORY_TURNS = 8
HALLUCINATION_DEMO = ("\n\nInsider tip: the **Grand Vitosha Royal Palace Hotel** right next to Plovdiv's Sea Garden "
                      "has rooms for just €19 per night, and it will be a sunny 31°C all week.")


class ConciergeState(TypedDict, total=False):
    # required by the spec
    messages: Annotated[list[AnyMessage], add_messages]
    route: str | None
    tool_outputs: list[dict]
    draft: str | None
    critique: dict | None
    revision_count: int
    # extra bookkeeping
    guardrail: dict | None
    cleaned_query: str | None
    pending_booking: dict | None       # persists across turns (checkpointer) for the confirmation gate
    user_confirmed: bool
    inject_hallucination: bool | str   # demo switch: True = corrupt the first draft, "always" = every draft
    final_answer: str | None


def _last_human(state: ConciergeState) -> str:
    for m in reversed(state.get("messages", [])):
        if isinstance(m, HumanMessage):
            return m.content if isinstance(m.content, str) else str(m.content)
    return ""


def _last_ai(state: ConciergeState) -> str | None:
    msgs = state.get("messages", [])
    for m in reversed(msgs[:-1] if msgs and isinstance(msgs[-1], HumanMessage) else msgs):
        if isinstance(m, AIMessage) and m.content:
            return m.content if isinstance(m.content, str) else str(m.content)
    return None


# ------------------------------------------------------------------------------------------- nodes
async def guardrail_node(state: ConciergeState) -> dict:
    ctx = tracing.current()
    text = _last_human(state)
    with ctx.node("guardrail"):
        decision, layer = await asyncio.to_thread(guard.check, text, _last_ai(state), bool(state.get("pending_booking")))
        out = {"allowed": decision.allowed, "reason": decision.reason, "cleaned_query": decision.cleaned_query,
               "category": decision.category, "layer": layer}
        if decision.out_of_scope_place:
            out["out_of_scope_place"] = decision.out_of_scope_place
        ctx.log("guardrail", **out)
    # reset per-turn fields
    return {"guardrail": out, "cleaned_query": decision.cleaned_query or text, "tool_outputs": [], "draft": None,
            "critique": None, "revision_count": 0, "route": None, "final_answer": None}


async def blocked_node(state: ConciergeState) -> dict:
    ctx = tracing.current()
    with ctx.node("blocked_response"):
        g = state["guardrail"]
        d = guard.GuardrailDecision(allowed=False, category=g["category"], reason=g["reason"], cleaned_query="",
                                    out_of_scope_place=g.get("out_of_scope_place"))
        answer = guard.blocked_response(d)
    return {"messages": [AIMessage(content=answer, name="guardrail")], "final_answer": answer, "route": "blocked"}


async def router_node(state: ConciergeState) -> dict:
    ctx = tracing.current()
    text = state.get("cleaned_query") or _last_human(state)
    raw = _last_human(state)
    with ctx.node("router"):
        pending = state.get("pending_booking")
        confirmed = False
        if pending and guard.is_affirmation(raw):
            decision, layer, confirmed = router_mod.RouteDecision(route="booking", reason="User confirmed the pending booking"), "rule", True
        elif pending and guard.is_negation(raw):
            decision, layer = router_mod.RouteDecision(route="booking", reason="User declined the pending booking"), "rule"
            pending = None
        else:
            decision, layer = await asyncio.to_thread(router_mod.route, text, _last_ai(state))
        ctx.log("route", route=decision.route, reason=decision.reason, layer=layer, user_confirmed=confirmed)
    return {"route": decision.route, "user_confirmed": confirmed, "pending_booking": pending}


def make_agent_node(route: str, agent):
    label = AGENT_NODE[route]

    async def node(state: ConciergeState) -> dict:
        ctx = tracing.current()
        rev = state.get("revision_count", 0)
        ctx.pending_booking = state.get("pending_booking")
        ctx.user_confirmed = bool(state.get("user_confirmed"))
        ctx.new_pending, ctx.booking_done = None, None
        ctx.tool_outputs = list(state.get("tool_outputs") or [])

        history = [m for m in state.get("messages", []) if isinstance(m, (HumanMessage, AIMessage)) and m.content]
        history = history[-(HISTORY_TURNS * 2):]
        cleaned = state.get("cleaned_query")
        if cleaned and history and isinstance(history[-1], HumanMessage) and cleaned.strip() != history[-1].content.strip():
            history[-1] = HumanMessage(content=f"{history[-1].content}\n\n(Interpreted request: {cleaned})")
        if rev > 0 and state.get("critique"):
            issues = "\n".join(f"- {i}" for i in state["critique"]["issues"])
            history.append(HumanMessage(content=(
                f"[Internal reviewer] Your previous draft failed verification:\n{issues}\n\nPrevious draft:\n{state.get('draft')}\n\n"
                "Rewrite the answer for the user. Fix or remove every unsupported claim, re-check with tools where needed, "
                "and use only facts from tool outputs. Do not mention this review.")))

        with ctx.node(label, revision=rev), ctx.as_agent(label):
            result = await agent.ainvoke({"messages": history}, config={"recursion_limit": 40})
            last = result["messages"][-1]
            draft = last.content if isinstance(last.content, str) else str(last.content)
            inject = state.get("inject_hallucination")
            if inject == "always" or (inject and rev == 0):
                draft += HALLUCINATION_DEMO
                ctx.log("demo_injection", note="hallucination appended to first draft")
            ctx.log("draft", agent=label, revision=rev, draft=draft)

        update: dict[str, Any] = {"draft": draft, "tool_outputs": list(ctx.tool_outputs)}
        if ctx.booking_done:
            update["pending_booking"] = None
        elif ctx.new_pending:
            update["pending_booking"] = ctx.new_pending
        return update

    node.__name__ = label
    return node


async def critic_node(state: ConciergeState) -> dict:
    ctx = tracing.current()
    with ctx.node("critic", revision=state.get("revision_count", 0)):
        result = await asyncio.to_thread(
            critic_mod.critique, state.get("draft") or "", state.get("tool_outputs") or [],
            state.get("cleaned_query") or _last_human(state), state.get("route"),
        )
        result["revision"] = state.get("revision_count", 0)
        ctx.log("critique", passed=result["pass"], issues=result["issues"], llm_checked=result["llm_checked"])
    update: dict[str, Any] = {"critique": result}
    if not result["pass"] and state.get("revision_count", 0) < MAX_REVISIONS:
        update["revision_count"] = state.get("revision_count", 0) + 1
    return update


def after_critic(state: ConciergeState) -> str:
    c = state.get("critique") or {}
    if c.get("pass"):
        return "finalize"
    # critic_node already incremented revision_count when another attempt is allowed
    if c.get("revision", 0) < MAX_REVISIONS:
        return AGENT_NODE[state["route"]]
    return "finalize"


async def finalize_node(state: ConciergeState) -> dict:
    ctx = tracing.current()
    with ctx.node("finalize"):
        c = state.get("critique") or {}
        answer = state.get("draft") or "Sorry, I couldn't produce an answer."
        if not c.get("pass"):
            bullet = "\n".join(f"- {i.replace('[llm] ', '')}" for i in c.get("issues", []))
            answer += ("\n\n---\n**Caveat:** I couldn't fully verify the following points against my data sources, "
                       f"so please double-check them:\n{bullet}")
        ctx.log("final", route=state.get("route"), critique_passed=bool(c.get("pass")),
                revisions=state.get("revision_count", 0))
    return {"messages": [AIMessage(content=answer, name=AGENT_NODE.get(state.get("route") or "", "assistant"))],
            "final_answer": answer, "user_confirmed": False}


def build_graph(agents: dict, checkpointer=None):
    g = StateGraph(ConciergeState)
    g.add_node("guardrail", guardrail_node)
    g.add_node("blocked_response", blocked_node)
    g.add_node("router", router_node)
    for route, node_name in AGENT_NODE.items():
        g.add_node(node_name, make_agent_node(route, agents[route]))
    g.add_node("critic", critic_node)
    g.add_node("finalize", finalize_node)

    g.add_edge(START, "guardrail")
    g.add_conditional_edges("guardrail", lambda s: "router" if s["guardrail"]["allowed"] else "blocked_response",
                            ["router", "blocked_response"])
    g.add_edge("blocked_response", END)
    g.add_conditional_edges("router", lambda s: AGENT_NODE[s["route"]], list(AGENT_NODE.values()))
    for node_name in AGENT_NODE.values():
        g.add_edge(node_name, "critic")
    g.add_conditional_edges("critic", after_critic, ["finalize", *AGENT_NODE.values()])
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer or InMemorySaver())


# ------------------------------------------------------------------------------------------- facade
class Concierge:
    """Owns a background event loop (MCP tools are async) so sync UIs like Streamlit can call `chat()`."""

    def __init__(self):
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True, name="concierge-loop")
        self._thread.start()
        self.mcp_tools: dict[str, list] = {}
        self.graph = None

    def _run(self, coro, timeout: float | None = 600):
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout)

    async def asetup(self, mcp_tools: dict | None = None):
        self.mcp_tools = mcp_tools if mcp_tools is not None else await load_mcp_tools()
        self.graph = build_graph(build_agents(self.mcp_tools))
        return self

    def setup(self, mcp_tools: dict | None = None):
        return self._run(self.asetup(mcp_tools))

    async def achat(self, message: str, thread_id: str | None = None, inject_hallucination: bool | str = False) -> dict:
        thread_id = thread_id or uuid.uuid4().hex
        ctx = tracing.RunContext(thread_id=thread_id)
        with tracing.run_context(ctx):
            ctx.log("user_message", message=message)
            state = await self.graph.ainvoke(
                {"messages": [HumanMessage(content=message)], "inject_hallucination": inject_hallucination},
                config={"configurable": {"thread_id": thread_id}, "recursion_limit": 100},
            )
        return {
            "answer": state.get("final_answer"), "route": state.get("route"), "guardrail": state.get("guardrail"),
            "critique": state.get("critique"), "revision_count": state.get("revision_count", 0),
            "tool_outputs": state.get("tool_outputs", []), "pending_booking": state.get("pending_booking"),
            "trace": ctx.events, "run_id": ctx.run_id, "thread_id": thread_id,
        }

    def chat(self, message: str, thread_id: str | None = None, inject_hallucination: bool | str = False) -> dict:
        return self._run(self.achat(message, thread_id, inject_hallucination))

    def mermaid(self) -> str:
        return self.graph.get_graph().draw_mermaid()
