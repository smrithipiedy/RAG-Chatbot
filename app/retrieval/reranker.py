"""
Reranker module.
Re-scores retrieved chunks by combining semantic similarity with normalized,
fuzzy, rarity-weighted (IDF) keyword overlap.
"""

import difflib
import math
import re
from typing import Dict, List, Set


def normalize_words(text: str) -> Set[str]:
    """Extract lowercase words (length >= 3) and strip simple plural 's'."""
    words = set()
    for word in re.findall(r"\b[a-zA-Z0-9]+\b", text.lower()):
        if len(word) < 3:
            continue
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        words.add(word)
    return words


def has_word_match(query_word: str, target_words: Set[str]) -> bool:
    """Match exact normalized words or close inflections like lose/lost."""
    if query_word in target_words:
        return True
    return len(query_word) >= 4 and bool(difflib.get_close_matches(query_word, target_words, n=1, cutoff=0.75))


def rerank_chunks(query: str, chunks: List[Dict]) -> List[Dict]:
    """Boost chunks that match rare, specific words (or close forms) from the query."""
    if not chunks:
        return []

    query_words = normalize_words(query)
    wants_number = any(p in query.lower() for p in ("how many", "how much", "percentage", "amount"))
    chunk_word_sets = [normalize_words(c["text"]) for c in chunks]
    num_chunks = len(chunks)

    reranked = []
    for chunk, words in zip(chunks, chunk_word_sets):
        keyword_bonus = 0.0
        for word in query_words:
            if has_word_match(word, words):
                doc_freq = sum(1 for wset in chunk_word_sets if has_word_match(word, wset))
                idf = math.log((num_chunks + 1) / (doc_freq + 1)) + 1.0
                keyword_bonus += 0.1 * idf
        if wants_number and re.search(r"\d", chunk["text"]):
            keyword_bonus += 0.05

        updated = dict(chunk)
        updated["rerank_score"] = round(chunk["score"] + keyword_bonus, 4)
        reranked.append(updated)

    reranked.sort(key=lambda item: item["rerank_score"], reverse=True)
    return reranked
