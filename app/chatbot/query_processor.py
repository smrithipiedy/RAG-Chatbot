"""
Query Processing module.
Cleans the user's question and fixes minor spelling mistakes using words
found in the indexed documents.
"""

import difflib
import re
from typing import Dict, List, Optional, Set

COMMON_WORDS = {
    "about", "after", "been", "before", "being", "between", "both", "could",
    "does", "doing", "during", "each", "from", "have", "having", "here",
    "into", "just", "many", "more", "most", "much", "other", "should",
    "some", "such", "than", "that", "their", "them", "then", "there",
    "these", "they", "this", "those", "through", "under", "very", "what",
    "when", "where", "which", "while", "whom", "whose", "will", "with",
    "would", "your",
}


def build_vocabulary(chunks: List[Dict]) -> Set[str]:
    """Collect unique words (length >= 4) from all indexed document chunks."""
    vocab: Set[str] = set()
    for chunk in chunks:
        words = re.findall(r"\b[a-zA-Z]{4,}\b", chunk.get("text", "").lower())
        vocab.update(words)
    return vocab


def correct_spelling(question: str, vocabulary: Set[str]) -> str:
    """
    Replace misspelled words in `question` with the closest match from
    `vocabulary` (built from the indexed documents).
    """
    if not vocabulary:
        return question

    vocab_list: Optional[List[str]] = None

    def _replace_word(match: re.Match) -> str:
        nonlocal vocab_list
        word = match.group(0)
        lower = word.lower()
        if len(lower) < 5 or lower in COMMON_WORDS or lower in vocabulary:
            return word
        if vocab_list is None:
            vocab_list = sorted(vocabulary)
        matches = difflib.get_close_matches(lower, vocab_list, n=1, cutoff=0.82)
        return matches[0] if matches else word

    return re.sub(r"\b[a-zA-Z]+\b", _replace_word, question)


def process_query(question: str, vocabulary: Optional[Set[str]] = None) -> str:
    """Clean extra spaces and optionally fix typos against document vocabulary."""
    if not question:
        return ""
    cleaned = re.sub(r"\s+", " ", question).strip()
    if vocabulary:
        cleaned = correct_spelling(cleaned, vocabulary)
    return cleaned
