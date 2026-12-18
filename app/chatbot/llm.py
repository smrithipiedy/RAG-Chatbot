"""
Groq LLM Client module.
Handles Groq API initialization, standalone query contextualization, and RAG answer generation.
"""

import os
from typing import Dict, Iterator, List, Optional
from groq import Groq

from app.chatbot.prompt_builder import build_contextualize_messages
from app.config import GROQ_API_KEY, GROQ_MODEL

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


def generate_llm_answer(
    messages: List[Dict[str, str]],
    model: Optional[str] = None,
    temperature: float = 0.1,
    max_tokens: int = 2048,
) -> str:
    """Send chat messages to the Groq API and return the assistant's text response."""
    client = get_groq_client()
    chosen_model = model or os.getenv("GROQ_MODEL", GROQ_MODEL)
    response = client.chat.completions.create(
        model=chosen_model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    content = response.choices[0].message.content or ""
    return content.strip()


def stream_llm_answer(
    messages: List[Dict[str, str]],
    model: Optional[str] = None,
    temperature: float = 0.1,
    max_tokens: int = 2048,
) -> Iterator[str]:
    """Stream text chunks from the Groq API for immediate first-token rendering."""
    client = get_groq_client()
    chosen_model = model or os.getenv("GROQ_MODEL", GROQ_MODEL)
    stream = client.chat.completions.create(
        model=chosen_model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        stream=True,
    )
    for chunk in stream:
        delta = chunk.choices[0].delta.content if chunk.choices else None
        if delta:
            yield delta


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
