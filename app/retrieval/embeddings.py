"""
Embedding Generation module.
Converts text chunks and user queries into numerical vectors using Sentence Transformers.
"""

from typing import List
import numpy as np
import torch
from sentence_transformers import SentenceTransformer

from app.config import EMBEDDING_MODEL

# Load the embedding model once and reuse it across calls
_model = None


def get_embedding_model() -> SentenceTransformer:
    """Load and cache the SentenceTransformer model (preferring local cache for instant startup)."""
    global _model
    if _model is None:
        try:
            _model = SentenceTransformer(EMBEDDING_MODEL, local_files_only=True)
        except Exception:
            _model = SentenceTransformer(EMBEDDING_MODEL)
    return _model


def generate_embeddings(texts: List[str], is_query: bool = False) -> np.ndarray:
    """
    Generate normalized float32 embeddings for a list of strings.
    Normalizing lets us use inner product in FAISS as cosine similarity.
    """
    if not texts:
        return np.empty((0, 0), dtype="float32")

    if is_query and "bge" in EMBEDDING_MODEL.lower():
        texts = [f"Represent this sentence for searching relevant passages: {t}" for t in texts]

    model = get_embedding_model()
    with torch.inference_mode():
        if len(texts) > 8:
            # Sort by length to minimize transformer padding on CPU, then restore original order
            order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
            sorted_texts = [texts[i] for i in order]
            sorted_vecs = model.encode(
                sorted_texts,
                normalize_embeddings=True,
                convert_to_numpy=True,
                batch_size=64,
                show_progress_bar=False,
            )
            vectors = np.empty_like(sorted_vecs)
            for pos, orig_idx in enumerate(order):
                vectors[orig_idx] = sorted_vecs[pos]
        else:
            vectors = model.encode(
                texts,
                normalize_embeddings=True,
                convert_to_numpy=True,
                batch_size=64,
                show_progress_bar=False,
            )
    return np.asarray(vectors, dtype="float32")
