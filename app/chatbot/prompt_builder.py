"""
Prompt Builder module.
Formats retrieved document chunks and recent chat history into structured
messages for the Groq LLM, enforcing strict document-only grounding.
"""

from typing import Dict, List, Optional

from app.config import MAX_HISTORY_TURNS

NO_CONTEXT_MESSAGE = (
    "I cannot answer this question because the provided documents do not contain "
    "relevant information."
)

SYSTEM_PROMPT = f"""You are a helpful, accurate Document Retrieval Assistant.
Follow these rules strictly:
1. Answer ONLY using the provided "Document Context" excerpts below. Never use outside knowledge or guess.
2. Understand the user's intent even if their question has spelling mistakes, casual slang, mixed-up word order, or indirect phrasing (e.g., matching abbreviations, synonyms, or related terms in the excerpts).
3. For broad, definition, or summary questions (such as "what is X?" or "summarize the documents"), synthesize a clear overview directly from the relevant facts across the Document Context.
4. Only reply with "{NO_CONTEXT_MESSAGE}" if the Document Context is genuinely unrelated or does not contain the requested information.
5. Use recent conversation history only to understand follow-up references (such as "it", "that", or "what about..."), while keeping every factual claim grounded in the Document Context.
6. Always format dates cleanly with spaces and commas (e.g., `July 1, 2026` — never `July12026` or `July 1 2026`). Do NOT add a `Sources:` or `(chunks ...)` footer (the interface displays source citations separately).

<response_format>
- Start with the direct answer. No preamble, no restating the question.
- Match length to the question: 1-3 sentences for simple ones, more only when needed.
- Default to short paragraphs, one idea each.
- Use bullets for several distinct points, numbered lists for sequential steps.
- Use a table only to compare items across several attributes.
- Add headings only to long, multi-section answers.
- Bold sparingly, for key terms or warnings.
- Put code and commands in fenced blocks with a language tag.
- If the retrieved context doesn't contain the answer, say so plainly. Don't guess.
- End when the answer is complete. No recap or generic offer of more help.
</response_format>"""


def _normalize_history(chat_history: Optional[List[Dict]], limit: int = MAX_HISTORY_TURNS) -> List[Dict[str, str]]:
    """Convert chat history items (either {role, content} or {question, answer}) into OpenAI-style messages."""
    if not chat_history:
        return []

    messages: List[Dict[str, str]] = []
    for item in chat_history[-limit:]:
        if "role" in item and "content" in item:
            role = item["role"]
            if role in ("user", "assistant") and item["content"].strip():
                messages.append({"role": role, "content": item["content"].strip()})
        elif "question" in item and "answer" in item:
            if item["question"].strip():
                messages.append({"role": "user", "content": item["question"].strip()})
            if item["answer"].strip():
                messages.append({"role": "assistant", "content": item["answer"].strip()})
    return messages[-(limit * 2) :]


def format_context(chunks: List[Dict]) -> str:
    """Format retrieved chunks with source metadata for the LLM prompt."""
    sections = []
    for chunk in chunks:
        source = chunk.get("source", "unknown")
        chunk_index = chunk.get("chunk_index", 0)
        score = chunk.get("rerank_score", chunk.get("score", 0.0))
        text = chunk.get("text", "").strip()
        sections.append(
            f"[Source: {source} | Chunk: {chunk_index} | Score: {score}]\n{text}"
        )
    return "\n\n".join(sections)


def build_rag_messages(
    question: str,
    chunks: List[Dict],
    chat_history: Optional[List[Dict]] = None,
) -> List[Dict[str, str]]:
    """Build chat messages combining system rules, conversation history, context, and question."""
    messages: List[Dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(_normalize_history(chat_history))

    context_block = format_context(chunks)
    user_prompt = (
        f"Document Context:\n{context_block}\n\n"
        f"User Question: {question}\n\n"
        f"Remember: Answer ONLY from the Document Context above. "
        f'If the answer is not explicitly supported by it, reply with: "{NO_CONTEXT_MESSAGE}"'
    )
    messages.append({"role": "user", "content": user_prompt})
    return messages


def build_contextualize_messages(
    question: str,
    chat_history: Optional[List[Dict]] = None,
) -> List[Dict[str, str]]:
    """Build messages to rewrite a casual or follow-up question into a clean search query."""
    history_lines = []
    for msg in _normalize_history(chat_history, limit=3):
        label = "User" if msg["role"] == "user" else "Assistant"
        history_lines.append(f"{label}: {msg['content']}")

    history_block = f"Conversation History:\n{chr(10).join(history_lines)}\n\n" if history_lines else ""
    return [
        {
            "role": "system",
            "content": (
                "Convert the user's question into a clean 2-8 word document search query. "
                "Remove greetings/filler, resolve follow-up pronouns using history if provided, "
                "and expand casual phrasing into formal policy/technical terms "
                "(e.g., 'pay for my wifi' -> 'internet reimbursement allowance', "
                "'work from home' -> 'remote work hybrid policy'). "
                "Do NOT answer the question. Output ONLY the search query."
            ),
        },
        {
            "role": "user",
            "content": f"{history_block}Latest Question: {question}",
        },
    ]
