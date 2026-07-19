"""Shared LLM provider: DeepSeek primary, OpenRouter fallback.

Both DeepSeek and OpenRouter expose OpenAI-compatible chat completion APIs,
so `langchain_openai.ChatOpenAI` works for either by pointing `base_url` at
the right host -- no separate SDK per provider.
"""
import logging
from functools import lru_cache

from langchain_core.language_models import BaseLanguageModel
from langchain_core.runnables import Runnable
from langchain_openai import ChatOpenAI

from backend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def _deepseek_llm(temperature: float) -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.deepseek_model,
        api_key=settings.deepseek_api_key or "unset",
        base_url=settings.deepseek_base_url,
        temperature=temperature,
    )


def _openrouter_llm(temperature: float) -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.openrouter_model,
        api_key=settings.openrouter_api_key or "unset",
        base_url=settings.openrouter_base_url,
        temperature=temperature,
    )


@lru_cache
def get_llm(temperature: float = 0.0) -> BaseLanguageModel:
    """Returns a DeepSeek chat model. Callers that need fallback behavior on
    an actual request failure should use `with_fallback` below rather than
    calling this directly, since a missing/expired key only surfaces once a
    real API call is attempted.
    """
    return _deepseek_llm(temperature)


def with_fallback(temperature: float = 0.0) -> Runnable:
    """DeepSeek model with LangChain's `.with_fallbacks()` wired to
    OpenRouter, satisfying NFR "Reliability: automatic fallback to
    OpenRouter if the DeepSeek API is unavailable."

    Returns a `RunnableWithFallbacks`, NOT a `BaseLanguageModel` -- fine for
    a direct `.invoke(prompt)` call, but it fails pydantic validation
    wherever LangChain expects a real `BaseLanguageModel` (SQLDatabaseToolkit,
    create_sql_agent) and has no `.bind_tools()` (AttributeError) either.
    Use `get_llm()` instead at any call site that needs one of those.
    """
    primary = _deepseek_llm(temperature)
    fallback = _openrouter_llm(temperature)
    return primary.with_fallbacks([fallback])
