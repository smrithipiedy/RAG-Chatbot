"""
Groq LLM Client module.
Handles Groq API initialization, standalone query contextualization, and RAG answer generation.
"""

import os
import re
from typing import Dict, Iterator, List, Optional
from groq import Groq

from app.chatbot.prompt_builder import build_contextualize_messages
from app.config import GROQ_API_KEY, GROQ_FALLBACK_MODEL, GROQ_MODEL


class LLMRateLimitError(RuntimeError):
    """Raised when both primary and fallback Groq models hit rate limits."""

_client: Optional[Groq] = None
_client_key: Optional[str] = None


def _get_api_key() -> str:
    """Return the active Groq API key from environment or config."""
    return os.getenv("GROQ_API_KEY", GROQ_API_KEY).strip()


def is_llm_configured() -> bool:
    """Return True if a Groq API key is configured."""
    key = _get_api_key()
    return bool(key and key != "your_groq_api_key_here")


def get_groq_client() -> Groq:
    """Lazily initialize and cache the Groq client."""
    global _client, _client_key
    api_key = _get_api_key()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured.")

    if _client is None or _client_key != api_key:
        _client = Groq(api_key=api_key)
        _client_key = api_key
    return _client


def _is_rate_limit_error(exc: Exception) -> bool:
    """Return True if a Groq API exception represents a 429 rate-limit error."""
    text = str(exc).lower()
    return "429" in text or "rate_limit" in text or "rate limit" in text


def _friendly_rate_limit_message(exc: Exception) -> str:
    """Build a clean, user-friendly message without exposing raw API details."""
    match = re.search(r"try again in\s+([0-9hms.]+)", str(exc), flags=re.IGNORECASE)
    if match:
        return (
            "I've temporarily reached the AI usage limit due to high demand. "
            f"Please try again in about **{match.group(1)}**."
        )
    return (
        "I've temporarily reached the AI usage limit due to high demand. "
        "Please try again in a few minutes."
    )


def _model_candidates(model: Optional[str]) -> List[str]:
    """Return primary model followed by distinct fallback model (if configured)."""
    primary = model or os.getenv("GROQ_MODEL", GROQ_MODEL)
    fallback = os.getenv("GROQ_FALLBACK_MODEL", GROQ_FALLBACK_MODEL).strip()
    candidates = [primary]
    if fallback and fallback != primary:
        candidates.append(fallback)
    return candidates


def generate_llm_answer(
    messages: List[Dict[str, str]],
    model: Optional[str] = None,
    temperature: float = 0.1,
    max_tokens: int = 2048,
) -> str:
    """Send chat messages to Groq, automatically retrying with fallback model on 429."""
    client = get_groq_client()
    last_exc: Optional[Exception] = None
    for candidate in _model_candidates(model):
        try:
            response = client.chat.completions.create(
                model=candidate,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            content = response.choices[0].message.content or ""
            return content.strip()
        except Exception as exc:
            if _is_rate_limit_error(exc):
                last_exc = exc
                continue
            if last_exc is not None and "model_not_found" in str(exc).lower():
                continue
            raise
    raise LLMRateLimitError(_friendly_rate_limit_message(last_exc or Exception()))


def stream_llm_answer(
    messages: List[Dict[str, str]],
    model: Optional[str] = None,
    temperature: float = 0.1,
    max_tokens: int = 2048,
) -> Iterator[str]:
    """Stream text chunks from Groq, automatically retrying with fallback model on 429."""
    client = get_groq_client()
    last_exc: Optional[Exception] = None
    for candidate in _model_candidates(model):
        try:
            stream = client.chat.completions.create(
                model=candidate,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True,
            )
            for chunk in stream:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    yield delta
            return
        except Exception as exc:
            if _is_rate_limit_error(exc):
                last_exc = exc
                continue
            if last_exc is not None and "model_not_found" in str(exc).lower():
                continue
            raise
    raise LLMRateLimitError(_friendly_rate_limit_message(last_exc or Exception()))


def contextualize_query(
    question: str,
    chat_history: Optional[List[Dict]] = None,
    force_rewrite: bool = False,
) -> str:
    """
    Rewrite follow-up, slangy, or garbled questions into a clean standalone search query.
    """
    if not is_llm_configured() or (not chat_history and not force_rewrite):
        return question

    try:
        messages = build_contextualize_messages(question, chat_history)
        rewritten = generate_llm_answer(messages, temperature=0.0, max_tokens=100)
        return rewritten if rewritten else question
    except Exception:
        return question
