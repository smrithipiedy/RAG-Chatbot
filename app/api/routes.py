"""
FastAPI Routes module.
Exposes simple REST endpoints for ingesting documents, asking questions, and viewing history.
"""

from pathlib import Path
from typing import Dict, List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.chatbot.response_generator import answer_question
from app.config import DATA_DIR
from app.database.db import get_chat_history, list_indexed_documents, save_indexed_documents
from app.ingestion.chunker import create_chunks_from_dataframe
from app.ingestion.document_loader import load_documents
from app.retrieval.embeddings import generate_embeddings
from app.retrieval.vector_store import VectorStore

router = APIRouter()
vector_store = VectorStore()


class QuestionRequest(BaseModel):
    question: str
    history: Optional[List[Dict[str, str]]] = None


class SourceCitation(BaseModel):
    source: str
    chunk_index: int
    score: float
    excerpt: str


class AnswerResponse(BaseModel):
    answer: str
    sources: List[SourceCitation]


def run_ingestion(data_dir: Path = DATA_DIR) -> Dict:
    """Run the full ingestion pipeline: Load -> Extract -> Clean -> Chunk -> Embed -> Store."""
    documents_df = load_documents(data_dir)
    if documents_df.empty:
        return {"documents_indexed": 0, "chunks_created": 0}

    chunks = create_chunks_from_dataframe(documents_df)
    texts = [chunk["text"] for chunk in chunks]
    embeddings = generate_embeddings(texts)

    vector_store.build_and_save(chunks, embeddings)

    # Track document metadata in SQLite
    doc_counts: Dict[str, Dict] = {}
    for _, row in documents_df.iterrows():
        filename = row["filename"]
        doc_chunks = sum(1 for c in chunks if c["source"] == filename)
        doc_counts[filename] = {
            "file_type": row["file_type"],
            "chunk_count": doc_chunks,
        }
    save_indexed_documents(doc_counts)

    return {
        "documents_indexed": len(documents_df),
        "chunks_created": len(chunks),
    }


@router.get("/health")
def health_check():
    """Simple health check endpoint."""
    return {"status": "ok"}


@router.post("/ingest")
def ingest_documents():
    """Load all documents from data/documents and build the vector index."""
    try:
        summary = run_ingestion()
        return {"message": "Ingestion completed.", **summary}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/ask", response_model=AnswerResponse)
def ask_question(payload: QuestionRequest):
    """Answer a question strictly from the indexed documents with source citations."""
    try:
        return answer_question(
            payload.question,
            vector_store=vector_store,
            chat_history=payload.history,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/documents")
def get_documents():
    """List all indexed documents stored in SQLite."""
    return {"documents": list_indexed_documents()}


@router.get("/history")
def get_history(limit: int = 20):
    """Return recent Q&A history from SQLite."""
    return {"history": get_chat_history(limit=limit)}
