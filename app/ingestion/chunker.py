"""
Text Chunking module.
Splits cleaned document text into smaller overlapping chunks for embedding and retrieval.
"""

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
    Split `text` into overlapping word-based chunks.

    Example:
        If chunk_size=200 and chunk_overlap=40, each chunk has up to 200 words
        and the next chunk starts 160 words after the previous one.
    """
    cleaned = clean_text(text)
    if not cleaned:
        return []

    words = cleaned.split()
    if len(words) <= chunk_size:
        return [cleaned]

    chunks = []
    step = max(1, chunk_size - chunk_overlap)
    for start in range(0, len(words), step):
        chunk_words = words[start : start + chunk_size]
        chunks.append(" ".join(chunk_words))
        if start + chunk_size >= len(words):
            break

    return chunks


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
