"""Tool wrappers. `recorded()` makes every tool call show up in the trace and in state.tool_outputs."""
from __future__ import annotations

import json
import time

from langchain_core.tools import BaseTool, StructuredTool

from concierge import tracing


def tool_output_to_text(out) -> str:
    """Normalise tool results (str, dict, MCP content blocks) to text for the LLM and the critic."""
    if isinstance(out, str):
        return out
    if isinstance(out, list):
        parts = []
        for block in out:
            if isinstance(block, dict) and "text" in block:
                parts.append(block["text"])
            elif hasattr(block, "text"):
                parts.append(block.text)
            else:
                parts.append(json.dumps(block, default=str) if not isinstance(block, str) else block)
        return "\n".join(parts)
    if isinstance(out, (dict, tuple)):
        return json.dumps(out, default=str, ensure_ascii=False)
    return str(out)


def recorded(tool: BaseTool) -> BaseTool:
    """Wrap a tool so its args + raw output are logged and kept for the critic."""

    async def _arun(**kwargs):
        ctx = tracing.current()
        t = time.time()
        try:
            out = tool_output_to_text(await tool.ainvoke(kwargs))
            ok = not out.lstrip().startswith(('{"error"', "Error", "{\n  \"error\""))
        except Exception as exc:  # noqa: BLE001 - surface tool errors to the LLM instead of crashing
            out, ok = json.dumps({"error": f"{type(exc).__name__}: {exc}"}), False
        ctx.record_tool(tool.name, kwargs, out, ok=ok, duration_ms=int((time.time() - t) * 1000))
        return out

    return StructuredTool(
        name=tool.name, description=tool.description, args_schema=tool.args_schema, coroutine=_arun,
    )
