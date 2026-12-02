"""LLM factory. Any OpenAI-compatible endpoint works (OpenAI, vLLM, Ollama, LM Studio, OpenRouter...)."""
from __future__ import annotations

import os
from functools import lru_cache

from langchain_openai import ChatOpenAI

from concierge import config

_override = None  # tests can inject a fake chat model


def set_llm_override(model) -> None:
    global _override
    _override = model
    get_llm.cache_clear()


def llm_configured() -> bool:
    return _override is not None or bool(config.LLM_API_KEY) or bool(config.LLM_BASE_URL)


@lru_cache(maxsize=4)
def get_llm(role: str = "agent"):
    if _override is not None:
        return _override
    kwargs = dict(
        model=config.CRITIC_MODEL if role == "critic" else config.LLM_MODEL,
        temperature=0.0 if role in {"critic", "router", "guardrail"} else config.LLM_TEMPERATURE,
        api_key=config.LLM_API_KEY or "not-needed",
        base_url=config.LLM_BASE_URL,
        max_retries=2,
        timeout=float(os.getenv("LLM_TIMEOUT", "120")),
    )
    if config.LLM_DISABLE_THINKING:
        kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}
    return ChatOpenAI(**kwargs)


def structured(llm, schema):
    method = os.getenv("STRUCTURED_OUTPUT_METHOD")  # "function_calling" | "json_schema" | "json_mode"
    return llm.with_structured_output(schema, method=method) if method else llm.with_structured_output(schema)
