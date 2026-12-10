"""
Vector Database module.
Stores and searches document chunk embeddings using FAISS.
"""

import pickle
from pathlib import Path
from typing import Dict, List, Tuple
import faiss
import numpy as np

from app.config import CHUNKS_STORE_PATH, FAISS_INDEX_PATH


class VectorStore:
    """Simple wrapper around a FAISS index and its matching text chunks."""

    def __init__(
        self,
        index_path: Path = FAISS_INDEX_PATH,
        chunks_path: Path = CHUNKS_STORE_PATH,
    ):
        self.index_path = Path(index_path)
        self.chunks_path = Path(chunks_path)
        self.index = None
        self.chunks: List[Dict] = []

    def build_and_save(self, chunks: List[Dict], embeddings: np.ndarray) -> None:
        """Create a new FAISS index from embeddings and save both index and chunks."""
        if len(chunks) == 0 or embeddings.size == 0:
            raise ValueError("Cannot build vector store with empty chunks or embeddings.")

        dimension = embeddings.shape[1]
        # IndexFlatIP computes inner product; with normalized vectors this equals cosine similarity
        self.index = faiss.IndexFlatIP(dimension)
        self.index.add(embeddings)
        self.chunks = chunks

        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.index, str(self.index_path))
        with open(self.chunks_path, "wb") as f:
            pickle.dump(self.chunks, f)

    def load(self) -> bool:
        """Load the FAISS index and chunk metadata from disk. Returns True if successful."""
        if not self.index_path.exists() or not self.chunks_path.exists():
            return False

        self.index = faiss.read_index(str(self.index_path))
        with open(self.chunks_path, "rb") as f:
            self.chunks = pickle.load(f)
        return True

    def search(self, query_embedding: np.ndarray, top_k: int = 3) -> List[Tuple[Dict, float]]:
        """
        Search the FAISS index for the `top_k` most similar chunks.
        Returns a list of (chunk_dict, similarity_score) tuples.
        """
        if self.index is None and not self.load():
            return []

        if self.index.ntotal == 0:
            return []

        k = min(top_k, self.index.ntotal)
        scores, indices = self.index.search(query_embedding, k)

        results: List[Tuple[Dict, float]] = []
        for idx, score in zip(indices[0], scores[0]):
            if 0 <= idx < len(self.chunks):
                results.append((self.chunks[idx], float(score)))
        return results
