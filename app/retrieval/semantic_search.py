"""
Semantic Retrieval module.
Embeds the user query and retrieves relevant document chunks from FAISS,
ensuring every matching document source is represented when multiple documents exist.
"""

from collections import defaultdict
from typing import Dict, List

from app.chatbot.llm import is_llm_configured
from app.config import MIN_SIMILARITY_SCORE, TOP_K
from app.retrieval.embeddings import generate_embeddings
from app.retrieval.reranker import has_word_match, normalize_words, rerank_chunks
from app.retrieval.vector_store import VectorStore


def _select_diverse_chunks(
    matches: List[tuple],
    top_k: int,
    min_score: float,
    query: str = "",
) -> List[Dict]:
    """
    Pick relevant chunks using round-robin across different source files.
    Accepts results if top score >= `min_score`, OR if a chunk meets `secondary_score`
    and matches at least one query keyword (handles casual/first-person phrasing).
    """
    if not matches:
        return []

    secondary_score = min_score * 0.65
    query_words = normalize_words(query)

    FILE_TYPE_ALIASES = {
        "excel": (".xlsx", ".xls"),
        "spreadsheet": (".xlsx", ".xls"),
        "word": (".docx",),
        "text": (".txt",),
    }

    query_lower = query.lower()
    llm_active = is_llm_configured()
    is_broad_summary = any(
        w in query_lower for w in ("summarize", "summary", "overview", "uploaded documents")
    )

    def _is_relevant_chunk(chunk: Dict, score: float) -> bool:
        # When the LLM is active, use a wider recall threshold (0.36) so messy/paraphrased
        # queries still reach the LLM, which strictly enforces document-only grounding.
        if llm_active:
            if is_broad_summary:
                return True
            if score >= min(min_score, 0.36):
                return True
            source_lower = chunk["source"].lower()
            source_words = normalize_words(source_lower)
            if any(len(w) >= 4 and has_word_match(w, source_words) for w in query_words):
                return score >= secondary_score
            for alias, exts in FILE_TYPE_ALIASES.items():
                if alias in query_words and source_lower.endswith(exts):
                    return True
            return False
        if score >= 0.72:
            return True
        if score < secondary_score:
            return False
        if not query_words:
            return True
        chunk_words = normalize_words(f"{chunk['source']} {chunk['text']}")
        matched = sum(1 for w in query_words if has_word_match(w, chunk_words))
        return matched >= 1

    by_source: Dict[str, List[Dict]] = defaultdict(list)

    for chunk, score in matches:
        if _is_relevant_chunk(chunk, score):
            by_source[chunk["source"]].append(
                {
                    "chunk_id": chunk["chunk_id"],
                    "source": chunk["source"],
                    "chunk_index": chunk["chunk_index"],
                    "text": chunk["text"],
                    "score": round(score, 4),
                }
            )

    if not by_source:
        return []

    for src in by_source:
        by_source[src] = rerank_chunks(query, by_source[src])

    # Sort sources by their highest-scoring chunk first
    ordered_sources = sorted(
        by_source.keys(),
        key=lambda src: by_source[src][0]["score"],
        reverse=True,
    )

    # Guarantee at least one chunk from every matching source, up to top_k when fewer sources match
    max_results = max(top_k, len(ordered_sources))
    selected: List[Dict] = []

    round_idx = 0
    while len(selected) < max_results:
        added_this_round = False
        for src in ordered_sources:
            if round_idx < len(by_source[src]):
                selected.append(by_source[src][round_idx])
                added_this_round = True
                if len(selected) >= max_results:
                    break
        if not added_this_round:
            break
        round_idx += 1

    return selected


def retrieve_relevant_chunks(
    query: str,
    vector_store: VectorStore,
    top_k: int = TOP_K,
    min_score: float = MIN_SIMILARITY_SCORE,
) -> List[Dict]:
    """
    Find relevant document chunks for `query` across all matching documents.
    """
    if not query.strip():
        return []

    if vector_store.index is None and not vector_store.load():
        return []

    total_chunks = vector_store.index.ntotal if vector_store.index is not None else 0
    if total_chunks == 0:
        return []

    query_vector = generate_embeddings([query], is_query=True)

    matches = vector_store.search(query_vector, top_k=total_chunks)
    is_summary_query = any(w in query.lower() for w in ("summarize", "summary", "overview"))
    effective_top_k = max(top_k, 6) if is_summary_query else top_k
    return _select_diverse_chunks(matches, top_k=effective_top_k, min_score=min_score, query=query)
