"""
Text Chunking module.
Splits cleaned document text into smaller overlapping chunks for embedding and retrieval.
"""

import re
from typing import Dict, List
import pandas as pd

from app.config import CHUNK_OVERLAP, CHUNK_SIZE
from app.ingestion.text_processor import clean_text


def chunk_text(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> List[str]:
    """
    Split `text` into overlapping chunks without cutting sentences in half.

    Example:
        If chunk_size=200 and chunk_overlap=40, each chunk collects complete sentences
        up to ~200 words, and keeps ~40 words of trailing sentences for the next chunk.
    """
    cleaned = clean_text(text)
    if not cleaned:
        return []

    if len(cleaned.split()) <= chunk_size:
        return [cleaned]

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", cleaned) if s.strip()]
    word_counts = [len(s.split()) for s in sentences]

    chunks: List[str] = []
    current_sentences: List[str] = []
    current_lengths: List[int] = []
    current_words = 0

    for sentence, sentence_words in zip(sentences, word_counts):
        # If adding this sentence exceeds chunk_size, save the current chunk first
        if current_sentences and current_words + sentence_words > chunk_size:
            chunks.append("\n".join(current_sentences))

            # Keep trailing sentences up to chunk_overlap words for context continuity
            overlap_sentences: List[str] = []
            overlap_lengths: List[int] = []
            overlap_words = 0
            for prev, prev_len in zip(reversed(current_sentences), reversed(current_lengths)):
                if overlap_words + prev_len > chunk_overlap and overlap_sentences:
                    break
                overlap_sentences.append(prev)
                overlap_lengths.append(prev_len)
                overlap_words += prev_len
            overlap_sentences.reverse()
            overlap_lengths.reverse()

            current_sentences = overlap_sentences
            current_lengths = overlap_lengths
            current_words = overlap_words

        current_sentences.append(sentence)
        current_lengths.append(sentence_words)
        current_words += sentence_words

    if current_sentences:
        chunks.append("\n".join(current_sentences))

    return chunks


def create_chunks_from_records(
    records: List[Dict],
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> List[Dict]:
    """Convert document dicts ({filename, text}) into chunk dictionaries."""
    all_chunks: List[Dict] = []
    for record in records:
        pieces = chunk_text(record["text"], chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        filename = record["filename"]
        for idx, piece in enumerate(pieces):
            all_chunks.append(
                {
                    "chunk_id": f"{filename}::chunk_{idx}",
                    "source": filename,
                    "chunk_index": idx,
                    "text": piece,
                }
            )
    return all_chunks


def create_chunks_from_dataframe(
    documents_df: pd.DataFrame,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> List[Dict]:
    """
    Convert a DataFrame of documents into a list of chunk dictionaries.
    Each chunk keeps its source filename so we can cite it later.
    """
    all_chunks: List[Dict] = []

    for _, row in documents_df.iterrows():
        pieces = chunk_text(row["text"], chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        for idx, piece in enumerate(pieces):
            all_chunks.append(
                {
                    "chunk_id": f"{row['filename']}::chunk_{idx}",
                    "source": row["filename"],
                    "chunk_index": idx,
                    "text": piece,
                }
            )

    return all_chunks
