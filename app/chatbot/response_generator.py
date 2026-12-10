"""
Response Generator module (Phase 1 — Extractive, No LLM).
Connects Query Processing -> Semantic Retrieval -> Reranking -> Extractive Answer + Citations.
"""

import math
import re
from collections import defaultdict
from typing import Dict, List

from app.chatbot.query_processor import build_vocabulary, process_query
from app.config import MIN_SIMILARITY_SCORE, TOP_K
from app.database.db import save_chat_turn
from app.retrieval.reranker import has_word_match, normalize_words, rerank_chunks
from app.retrieval.semantic_search import retrieve_relevant_chunks
from app.retrieval.vector_store import VectorStore

NO_CONTEXT_MESSAGE = (
    "I cannot answer this question because the provided documents do not contain "
    "relevant information."
)


def _rank_sentences(sentences: List[str], query_text: str) -> List[str]:
    """Rank `sentences` by rarity-weighted (IDF) keyword match with `query_text`."""
    candidates = [s for s in sentences if len(s.split()) >= 4] or sentences
    if not candidates:
        return []

    query_words = normalize_words(query_text)
    sentence_word_sets = [normalize_words(s) for s in candidates]
    total = len(candidates)

    scored = []
    for idx, (sentence, words) in enumerate(zip(candidates, sentence_word_sets)):
        score = 0.0
        for word in query_words:
            if has_word_match(word, words):
                freq = sum(1 for wset in sentence_word_sets if has_word_match(word, wset))
                score += math.log((total + 1) / (freq + 1)) + 1.0
        scored.append((score, idx, sentence))

    scored.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in scored]


def _split_sentences(text: str) -> List[str]:
    """Split text into clean sentences or lines."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
    return sentences if sentences else [text]


def extract_relevant_excerpt(
    chunk_text: str,
    question: str,
    answer: str = "",
    max_length: int = 220,
) -> str:
    """Pick the best matching sentence from `chunk_text` and trim to `max_length`."""
    best = _rank_sentences(_split_sentences(chunk_text), f"{question} {answer}")[0]
    if len(best) <= max_length:
        return best
    return best[:max_length].rstrip() + "..."


def build_extractive_answer(question: str, reranked_chunks: List[Dict]) -> str:
    """Group retrieved chunks by source file and pick the top matching sentences."""
    grouped: Dict[str, List[Dict]] = defaultdict(list)
    for chunk in reranked_chunks:
        grouped[chunk["source"]].append(chunk)

    sections = []
    for source, chunks in grouped.items():
        all_sentences: List[str] = []
        for chunk in chunks:
            all_sentences.extend(_split_sentences(chunk["text"]))
        top_sentences = _rank_sentences(all_sentences, question)[:3]
        bullets = "\n".join(f"- {s}" for s in top_sentences)
        sections.append(f"**From `{source}`:**\n{bullets}")
    return "\n\n".join(sections)


def answer_question(
    question: str,
    vector_store: VectorStore,
    top_k: int = TOP_K,
    min_score: float = MIN_SIMILARITY_SCORE,
    save_history: bool = True,
) -> Dict:
    """Run the Phase 1 retrieval Q&A flow and return extracted answers with citations."""
    if not vector_store.chunks:
        vector_store.load()

    cleaned_question = process_query(question, vocabulary=build_vocabulary(vector_store.chunks))
    if not cleaned_question:
        return {"answer": "Please enter a valid question.", "sources": []}

    retrieved = retrieve_relevant_chunks(
        cleaned_question,
        vector_store=vector_store,
        top_k=top_k,
        min_score=min_score,
    )
    if not retrieved:
        if save_history:
            save_chat_turn(cleaned_question, NO_CONTEXT_MESSAGE, [])
        return {"answer": NO_CONTEXT_MESSAGE, "sources": []}

    reranked = rerank_chunks(cleaned_question, retrieved)
    answer = build_extractive_answer(cleaned_question, reranked)
    sources = [
        {
            "source": chunk["source"],
            "chunk_index": chunk["chunk_index"],
            "score": chunk["score"],
            "excerpt": extract_relevant_excerpt(chunk["text"], cleaned_question, answer),
        }
        for chunk in reranked
    ]

    if save_history:
        save_chat_turn(cleaned_question, answer, sources)

    return {"answer": answer, "sources": sources}
