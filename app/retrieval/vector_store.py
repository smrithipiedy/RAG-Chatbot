"""
Vector Database module.
Stores and searches document chunk embeddings using FAISS.
"""

import logging
import os
import pickle
import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
import faiss
import numpy as np

from app.config import CHUNKS_STORE_PATH, FAISS_INDEX_PATH


logger = logging.getLogger(__name__)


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
        self._vocab: Optional[Set[str]] = None

    def get_vocabulary(self) -> Set[str]:
        """Return cached word vocabulary (length >= 4) for fast typo correction."""
        if self._vocab is None:
            vocab: Set[str] = set()
            for chunk in self.chunks:
                vocab.update(re.findall(r"\b[a-zA-Z]{4,}\b", chunk.get("text", "").lower()))
            self._vocab = vocab
        return self._vocab

    def build_and_save(self, chunks: List[Dict], embeddings: np.ndarray) -> None:
        """Create a new FAISS index from embeddings and save both index and chunks."""
        if len(chunks) == 0 or embeddings.size == 0:
            raise ValueError("Cannot build vector store with empty chunks or embeddings.")

        dimension = embeddings.shape[1]
        # IndexFlatIP computes inner product; with normalized vectors this equals cosine similarity
        self.index = faiss.IndexFlatIP(dimension)
        self.index.add(embeddings)
        self.chunks = chunks
        self._vocab = None

        self._save()

    def _save(self) -> None:
        """Write index and chunks atomically (temp file + rename) so a crash never leaves a partial file."""
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_index = self.index_path.with_name(self.index_path.name + ".tmp")
        tmp_chunks = self.chunks_path.with_name(self.chunks_path.name + ".tmp")
        faiss.write_index(self.index, str(tmp_index))
        with open(tmp_chunks, "wb") as f:
            pickle.dump(self.chunks, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_index, self.index_path)
        os.replace(tmp_chunks, self.chunks_path)

    def load(self) -> bool:
        """Load the FAISS index and chunk metadata from disk. Returns True if successful."""
        if not self.index_path.exists() or not self.chunks_path.exists():
            return False

        try:
            index = faiss.read_index(str(self.index_path))
            with open(self.chunks_path, "rb") as f:
                chunks = pickle.load(f)
        except Exception as exc:  # corrupt/truncated files: treat as an empty store
            logger.error("Corrupt vector store at %s (%s); discarding it.", self.index_path, exc)
            self.index = None
            self.chunks = []
            self._vocab = None
            for path in (self.index_path, self.chunks_path):
                try:
                    path.unlink()
                except OSError:
                    pass
            return False
        self.index = index
        self.chunks = chunks
        self._vocab = None
        return True

    def clear(self) -> None:
        """Clear the in-memory index and remove persisted index files if present."""
        self.index = None
        self.chunks = []
        self._vocab = None
        if self.index_path.exists():
            self.index_path.unlink()
        if self.chunks_path.exists():
            self.chunks_path.unlink()

    def add_chunks(self, new_chunks: List[Dict], new_embeddings: np.ndarray) -> None:
        """Incrementally append chunks and embeddings without rebuilding existing vectors."""
        if not new_chunks or new_embeddings.size == 0:
            return
        if self.index is None and not self.load():
            self.build_and_save(new_chunks, new_embeddings)
            return
        self.index.add(new_embeddings)
        self.chunks.extend(new_chunks)
        self._vocab = None
        self._save()

    def remove_source(self, source_name: str) -> None:
        """Remove all chunks for `source_name` without re-embedding remaining documents."""
        self.remove_sources([source_name])

    def remove_sources(self, source_names: List[str]) -> None:
        """Remove all chunks for `source_names` in a single pass without re-embedding."""
        if not source_names:
            return
        if self.index is None and not self.load():
            return
        targets = set(source_names)
        keep_indices = [i for i, c in enumerate(self.chunks) if c.get("source") not in targets]
        if len(keep_indices) == len(self.chunks):
            return
        if not keep_indices:
            self.clear()
            return

        all_vectors = self.index.reconstruct_n(0, self.index.ntotal)
        kept_vectors = np.asarray(all_vectors[keep_indices], dtype="float32")
        kept_chunks = [self.chunks[i] for i in keep_indices]
        self.build_and_save(kept_chunks, kept_vectors)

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
