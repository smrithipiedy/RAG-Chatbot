"""
Embedding Generation module.
Converts text chunks and user queries into numerical vectors using Sentence Transformers.
"""

from typing import List
import numpy as np
from sentence_transformers import SentenceTransformer

from app.config import EMBEDDING_MODEL

# Load the embedding model once and reuse it across calls
_model = None


def get_embedding_model() -> SentenceTransformer:
    """Load and cache the SentenceTransformer model."""
    global _model
    if _model is None:
        _model = SentenceTransformer(EMBEDDING_MODEL)
    return _model


def generate_embeddings(texts: List[str]) -> np.ndarray:
    """
    Generate normalized float32 embeddings for a list of strings.
    Normalizing lets us use inner product in FAISS as cosine similarity.
    """
    if not texts:
        return np.empty((0, 0), dtype="float32")

    model = get_embedding_model()
    vectors = model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
    return np.asarray(vectors, dtype="float32")
