"""
Embedding Generation module.
Converts text chunks and user queries into normalized vectors using FastEmbed (ONNX Runtime).
"""

from typing import List
import numpy as np
from fastembed import TextEmbedding

from app.config import EMBEDDING_MODEL

_model = None


def get_embedding_model() -> TextEmbedding:
    """Load and cache the FastEmbed ONNX model (preferring local cache for fast startup)."""
    global _model
    if _model is None:
        try:
            _model = TextEmbedding(model_name=EMBEDDING_MODEL, local_files_only=True)
        except Exception:
            _model = TextEmbedding(model_name=EMBEDDING_MODEL)
    return _model


def generate_embeddings(texts: List[str], is_query: bool = False) -> np.ndarray:
    """
    Generate L2-normalized float32 embeddings for a list of strings.
    Normalizing lets us use inner product in FAISS as cosine similarity.
    """
    if not texts:
        return np.empty((0, 0), dtype="float32")

    model = get_embedding_model()
    raw = model.query_embed(texts) if is_query else model.embed(texts)
    vectors = np.asarray(list(raw), dtype="float32")
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.maximum(norms, 1e-12)
