"""
Response Generator module.
Connects Query Processing -> Contextualization -> Semantic Retrieval -> Reranking ->
Groq LLM Synthesis (with extractive fallback) + Source Citations.
"""

import math
import re
from collections import defaultdict
from typing import Dict, Iterator, List, Optional, Tuple

from app.chatbot.llm import (
    contextualize_query,
    generate_llm_answer,
    is_llm_configured,
    stream_llm_answer,
)
from app.chatbot.prompt_builder import NO_CONTEXT_MESSAGE, build_rag_messages
from app.chatbot.query_processor import build_vocabulary, process_query
from app.config import MIN_SIMILARITY_SCORE, TOP_K
from app.database.db import save_chat_turn
from app.ingestion.text_processor import fix_squished_dates
from app.retrieval.reranker import has_word_match, normalize_words, rerank_chunks
from app.retrieval.semantic_search import retrieve_relevant_chunks
from app.retrieval.vector_store import VectorStore

LEAD_IN_PATTERNS = ("table below", "following", "summarizes")


def _split_sentences(text: str) -> List[str]:
    """Join wrapped PDF lines and split text into clean sentences or lines."""
    joined = re.sub(r"(?<=[a-zA-Z0-9,-])\n(?=[a-zA-Z(])", " ", text)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", joined) if s.strip()]
    return sentences if sentences else [text]


def _rank_sentences(sentences: List[str], query_text: str) -> List[Tuple[str, float]]:
    """
    Score and rank `sentences` by rarity-weighted (IDF) keyword match with `query_text`,
    returning unique `(sentence, keyword_score)` pairs.
    """
    candidates = [s for s in sentences if len(s.split()) >= 6] or sentences
    if not candidates:
        return []

    query_words = normalize_words(query_text)
    sentence_word_sets = [normalize_words(s) for s in candidates]
    total = len(candidates)

    scored = []
    for idx, (sentence, words) in enumerate(zip(candidates, sentence_word_sets)):
        kw_score = 0.0
        for word in query_words:
            if has_word_match(word, words):
                freq = sum(1 for wset in sentence_word_sets if has_word_match(word, wset))
                kw_score += math.log((total + 1) / (freq + 1)) + 1.0
        total_score = kw_score + (1.5 if sentence.endswith((".", "!", "?")) else 0.0)
        scored.append((total_score, kw_score, idx, sentence))

    scored.sort(key=lambda item: (-item[0], item[2]))
    seen = set()
    unique: List[Tuple[str, float]] = []
    for _, kw_score, _, sentence in scored:
        key = sentence.lower()
        if key not in seen:
            seen.add(key)
            unique.append((sentence, kw_score))
    return unique


def _expand_lead_in(
    top_sentence: str,
    source_chunks: List[Dict],
    all_chunks: Optional[List[Dict]] = None,
) -> Optional[List[str]]:
    """
    If `top_sentence` introduces a table or list (e.g. 'The table below...'),
    collect the following lines/rows until the next numbered section heading.
    """
    lower = top_sentence.lower()
    is_lead_in = top_sentence.endswith(":") or any(p in lower for p in LEAD_IN_PATTERNS)
    if not is_lead_in:
        return None

    # Build ordered lines from the top chunk and its immediate next chunk (if any)
    source = source_chunks[0]["source"]
    start_idx = source_chunks[0]["chunk_index"]
    pool = all_chunks if all_chunks else source_chunks
    ordered_chunks = sorted(
        [c for c in pool if c["source"] == source and start_idx <= c["chunk_index"] <= start_idx + 1],
        key=lambda c: c["chunk_index"],
    )

    lines: List[str] = []
    for chunk in ordered_chunks:
        for line in _split_sentences(chunk["text"]):
            if line not in lines:
                lines.append(line)

    if top_sentence not in lines:
        return None

    pos = lines.index(top_sentence)
    collected = [top_sentence]
    for line in lines[pos + 1 :]:
        if re.match(r"^\d+\.$", line) or re.match(r"^\d+\.\s+[A-Z]", line):
            break
        if re.match(r"^\[Page \d+\]$", line) or (line.startswith("Page ") and " of " in line):
            continue
        collected.append(line)
        if len(collected) >= 18:
            break

    return collected if len(collected) > 1 else None


def extract_relevant_excerpt(
    chunk_text: str,
    question: str,
    answer: str = "",
    max_length: int = 220,
) -> str:
    """Pick the best matching sentence from `chunk_text` and trim to `max_length`."""
    best = _rank_sentences(_split_sentences(chunk_text), f"{question} {answer}")[0][0]
    if len(best) <= max_length:
        return best
    return best[:max_length].rstrip() + "..."


def build_extractive_answer(
    question: str,
    reranked_chunks: List[Dict],
    all_chunks: Optional[List[Dict]] = None,
) -> str:
    """Group retrieved chunks by source and format clean, complete answers."""
    grouped: Dict[str, List[Dict]] = defaultdict(list)
    for chunk in reranked_chunks:
        grouped[chunk["source"]].append(chunk)

    sections = []
    for source, chunks in grouped.items():
        all_sentences: List[str] = []
        for chunk in chunks:
            all_sentences.extend(_split_sentences(chunk["text"]))

        ranked = _rank_sentences(all_sentences, question)
        best_kw = ranked[0][1] if ranked else 0.0

        expanded = None
        for sentence, kw in ranked[:2]:
            if (best_kw == 0 or kw >= best_kw * 0.65):
                expanded = _expand_lead_in(sentence, chunks, all_chunks=all_chunks)
                if expanded:
                    break

        if expanded:
            selected = expanded
        elif best_kw > 0:
            selected = [s for s, kw in ranked if kw >= best_kw * 0.65][:3]
        else:
            selected = [s for s, _ in ranked[:2]]

        trimmed = [s if len(s) <= 280 else s[:280].rsplit(" ", 1)[0] + "..." for s in selected]
        bullets = "\n".join(f"- {s}" for s in trimmed)
        sections.append(f"**From `{source}`:**\n{bullets}")
    return "\n\n".join(sections)


def _clean_llm_output(text: str) -> str:
    """Remove stray markdown dividers (`---`) or redundant `Sources:` footers from LLM output."""
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if re.match(r"^-{3,}$", stripped):
            continue
        if re.match(r"^\*{0,2}sources?\s*:", stripped, flags=re.IGNORECASE):
            continue
        lines.append(line)
    return fix_squished_dates("\n".join(lines).strip())


def _refuse_answer(question: str, save_history: bool) -> Dict:
    """Optionally log a refusal turn and return the standard out-of-scope response."""
    if save_history:
        save_chat_turn(question, NO_CONTEXT_MESSAGE, [])
    return {"answer": NO_CONTEXT_MESSAGE, "sources": []}


def answer_question(
    question: str,
    vector_store: VectorStore,
    top_k: int = TOP_K,
    min_score: float = MIN_SIMILARITY_SCORE,
    save_history: bool = True,
    chat_history: Optional[List[Dict]] = None,
    use_llm: bool = True,
) -> Dict:
    """
    Run the RAG Q&A pipeline:
    clean/correct query -> contextualize follow-ups -> retrieve & rerank ->
    generate structured Groq LLM answer (or extractive fallback) with citations.
    """
    if not vector_store.chunks:
        vector_store.load()

    cleaned_question = process_query(question, vocabulary=vector_store.get_vocabulary())
    if not cleaned_question:
        return {"answer": "Please enter a valid question.", "sources": []}

    llm_active = use_llm and is_llm_configured()
    search_query = (
        contextualize_query(cleaned_question, chat_history)
        if llm_active and chat_history
        else cleaned_question
    )

    retrieved = retrieve_relevant_chunks(
        search_query, vector_store=vector_store, top_k=top_k, min_score=min_score
    )
    if not retrieved and llm_active and not chat_history:
        rewritten = contextualize_query(cleaned_question, force_rewrite=True)
        if rewritten.lower() != search_query.lower():
            search_query = rewritten
            retrieved = retrieve_relevant_chunks(
                search_query, vector_store=vector_store, top_k=top_k, min_score=min_score
            )
    if not retrieved:
        return _refuse_answer(cleaned_question, save_history)

    reranked = rerank_chunks(search_query, retrieved)

    if llm_active:
        messages = build_rag_messages(cleaned_question, reranked, chat_history=chat_history)
        answer = generate_llm_answer(messages)
        if not answer or NO_CONTEXT_MESSAGE.lower() in answer.lower():
            return _refuse_answer(cleaned_question, save_history)
        cited_chunks = [c for c in reranked if c["source"].lower() in answer.lower()]
        reranked = cited_chunks if cited_chunks else reranked[:3]
        answer = _clean_llm_output(answer)
    else:
        answer = build_extractive_answer(search_query, reranked, all_chunks=vector_store.chunks)

    sources = [
        {
            "source": chunk["source"],
            "chunk_index": chunk["chunk_index"],
            "score": chunk["score"],
            "excerpt": extract_relevant_excerpt(chunk["text"], search_query, answer),
        }
        for chunk in reranked
    ]

    if save_history:
        save_chat_turn(cleaned_question, answer, sources)

    return {"answer": answer, "sources": sources}


def stream_answer_question(
    question: str,
    vector_store: VectorStore,
    top_k: int = TOP_K,
    min_score: float = MIN_SIMILARITY_SCORE,
    chat_history: Optional[List[Dict]] = None,
) -> Iterator[Dict]:
    """Stream answer tokens via SSE-ready dicts and emit final cleaned answer + sources."""
    if not vector_store.chunks:
        vector_store.load()

    cleaned_question = process_query(question, vocabulary=vector_store.get_vocabulary())
    if not cleaned_question:
        yield {"type": "done", "answer": "Please enter a valid question.", "sources": []}
        return

    llm_active = is_llm_configured()
    search_query = (
        contextualize_query(cleaned_question, chat_history)
        if llm_active and chat_history
        else cleaned_question
    )

    retrieved = retrieve_relevant_chunks(
        search_query, vector_store=vector_store, top_k=top_k, min_score=min_score
    )
    if not retrieved and llm_active and not chat_history:
        rewritten = contextualize_query(cleaned_question, force_rewrite=True)
        if rewritten.lower() != search_query.lower():
            search_query = rewritten
            retrieved = retrieve_relevant_chunks(
                search_query, vector_store=vector_store, top_k=top_k, min_score=min_score
            )
    if not retrieved:
        yield {"type": "done", "answer": NO_CONTEXT_MESSAGE, "sources": []}
        return

    reranked = rerank_chunks(search_query, retrieved)

    if llm_active:
        messages = build_rag_messages(cleaned_question, reranked, chat_history=chat_history)
        parts: List[str] = []
        for token in stream_llm_answer(messages):
            parts.append(token)
            yield {"type": "token", "text": token}
        raw_answer = "".join(parts).strip()
        if not raw_answer or NO_CONTEXT_MESSAGE.lower() in raw_answer.lower():
            yield {"type": "done", "answer": NO_CONTEXT_MESSAGE, "sources": []}
            return
        cited_chunks = [c for c in reranked if c["source"].lower() in raw_answer.lower()]
        reranked = cited_chunks if cited_chunks else reranked[:3]
        answer = _clean_llm_output(raw_answer)
    else:
        answer = build_extractive_answer(search_query, reranked, all_chunks=vector_store.chunks)

    sources = [
        {
            "source": chunk["source"],
            "chunk_index": chunk["chunk_index"],
            "score": chunk["score"],
            "excerpt": extract_relevant_excerpt(chunk["text"], search_query, answer),
        }
        for chunk in reranked
    ]
    yield {"type": "done", "answer": answer, "sources": sources}
