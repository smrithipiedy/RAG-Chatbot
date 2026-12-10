"""
Reranker module.
Re-scores retrieved chunks by combining semantic similarity with simple keyword overlap.
"""

from typing import Dict, List


def rerank_chunks(query: str, chunks: List[Dict]) -> List[Dict]:
    """
    Boost chunks that also contain exact words from the user's question.
    Keeps the logic simple and transparent for beginners.
    """
    if not chunks:
        return []

    query_words = {word.lower().strip("?.,!") for word in query.split() if len(word) > 2}

    reranked = []
    for chunk in chunks:
        chunk_words = {word.lower().strip("?.,!") for word in chunk["text"].split()}
        overlap_count = len(query_words & chunk_words)
        keyword_bonus = 0.05 * overlap_count

        updated = dict(chunk)
        updated["rerank_score"] = round(chunk["score"] + keyword_bonus, 4)
        reranked.append(updated)

    reranked.sort(key=lambda item: item["rerank_score"], reverse=True)
    return reranked
