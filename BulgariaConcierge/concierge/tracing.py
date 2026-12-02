"""Run context + tracing: every node transition and tool call is logged to the console and a JSONL file."""
from __future__ import annotations

import contextlib
import contextvars
import datetime as dt
import json
import logging
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from concierge.config import TRACE_DIR

log = logging.getLogger("concierge.trace")
_file_lock = threading.Lock()


def _short(v: Any, n: int = 400) -> Any:
    if isinstance(v, str) and len(v) > n:
        return v[:n] + f"... [{len(v)} chars]"
    return v


@dataclass
class RunContext:
    """Per-turn context shared (via contextvars) by graph nodes and tools."""
    thread_id: str
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    events: list[dict] = field(default_factory=list)
    tool_outputs: list[dict] = field(default_factory=list)
    # booking-confirmation gate
    pending_booking: dict | None = None      # pending booking carried over from the previous turn
    user_confirmed: bool = False             # did the user's latest message confirm it?
    new_pending: dict | None = None          # set by prepare_booking this turn
    booking_done: dict | None = None         # set by insert_booking this turn
    started: float = field(default_factory=time.time)

    @property
    def agent(self) -> str:
        # a ContextVar (not a shared list) so parallel sub-agent tool calls keep their own label
        return _agent.get()

    # ------------------------------------------------------------------ logging
    def log(self, kind: str, **data: Any) -> dict:
        event = {
            "ts": dt.datetime.now().isoformat(timespec="milliseconds"),
            "t_ms": int((time.time() - self.started) * 1000),
            "run_id": self.run_id, "thread_id": self.thread_id, "kind": kind, **data,
        }
        self.events.append(event)
        pretty = " ".join(f"{k}={_short(v, 160)!r}" for k, v in data.items())
        log.info("[%s] %-12s %s", self.run_id, kind, pretty)
        TRACE_DIR.mkdir(parents=True, exist_ok=True)
        with _file_lock, open(TRACE_DIR / f"trace_{dt.date.today().isoformat()}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({k: _short(v, 4000) for k, v in event.items()}, default=str) + "\n")
        return event

    @contextlib.contextmanager
    def node(self, name: str, **data: Any):
        self.log("node_enter", node=name, **data)
        t = time.time()
        try:
            yield
        finally:
            self.log("node_exit", node=name, duration_ms=int((time.time() - t) * 1000))

    @contextlib.contextmanager
    def as_agent(self, name: str):
        token = _agent.set(name)
        try:
            yield
        finally:
            _agent.reset(token)

    def record_tool(self, tool: str, args: dict, output: str, ok: bool = True, duration_ms: int = 0) -> None:
        rec = {"tool": tool, "agent": self.agent, "args": args, "output": output, "ok": ok}
        self.tool_outputs.append(rec)
        self.log("tool_call", agent=self.agent, tool=tool, args=args, ok=ok, duration_ms=duration_ms,
                 output=_short(output, 600))


_agent: contextvars.ContextVar[str] = contextvars.ContextVar("concierge_agent", default="graph")
_current: contextvars.ContextVar[RunContext | None] = contextvars.ContextVar("concierge_run", default=None)


def current() -> RunContext:
    ctx = _current.get()
    if ctx is None:  # tools used outside a graph run (tests, notebooks)
        ctx = RunContext(thread_id="adhoc")
        _current.set(ctx)
    return ctx


@contextlib.contextmanager
def run_context(ctx: RunContext):
    token = _current.set(ctx)
    try:
        yield ctx
    finally:
        _current.reset(token)
