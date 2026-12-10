"""
Semantic Retrieval module.
Embeds the user query and retrieves relevant document chunks from FAISS,
ensuring every matching document source is represented when multiple documents exist.
"""

from collections import defaultdict
from typing import Dict, List

from app.config import MIN_SIMILARITY_SCORE, TOP_K
from app.retrieval.embeddings import generate_embeddings
from app.retrieval.vector_store import VectorStore


def _select_diverse_chunks(matches: List[tuple], top_k: int, min_score: float) -> List[Dict]:
    """
    Pick relevant chunks using round-robin across different source files.
    At least one chunk must meet `min_score` (confirming the question is in-scope).
    Once confirmed, other documents that meet `secondary_score` are also included
    so general questions cover all relevant documents.
    """
    if not matches or matches[0][1] < min_score:
        return []

    secondary_score = min_score * 0.65
    by_source: Dict[str, List[Dict]] = defaultdict(list)

    for chunk, score in matches:
        if score >= secondary_score:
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

    query_vector = generate_embeddings([query])

    if vector_store.index is None and not vector_store.load():
        return []

    total_chunks = vector_store.index.ntotal if vector_store.index is not None else 0
    if total_chunks == 0:
        return []

    matches = vector_store.search(query_vector, top_k=total_chunks)
    return _select_diverse_chunks(matches, top_k=top_k, min_score=min_score)
