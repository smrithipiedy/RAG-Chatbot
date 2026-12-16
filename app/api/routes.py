"""
FastAPI Routes module.
Exposes simple REST endpoints for ingesting documents, asking questions, and viewing history.
"""

from pathlib import Path
from typing import Dict, List, Optional
from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from app.chatbot.response_generator import answer_question
from app.config import DATA_DIR
from app.database.db import list_indexed_documents, save_indexed_documents
from app.ingestion.chunker import create_chunks_from_dataframe, create_chunks_from_records
from app.ingestion.document_loader import SUPPORTED_EXTENSIONS, load_documents
from app.ingestion.pdf_parser import extract_text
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
        vector_store.clear()
        save_indexed_documents({})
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
            save_history=False,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/documents")
def get_documents():
    """List all indexed documents stored in SQLite."""
    return {"documents": list_indexed_documents()}


def _sync_sqlite_documents_from_chunks() -> None:
    """Sync the SQLite `documents` table directly from the current `vector_store.chunks`."""
    doc_counts: Dict[str, Dict] = {}
    for chunk in vector_store.chunks:
        src = chunk["source"]
        if src not in doc_counts:
            doc_counts[src] = {
                "file_type": Path(src).suffix.lower(),
                "chunk_count": 0,
            }
        doc_counts[src]["chunk_count"] += 1
    save_indexed_documents(doc_counts)


@router.post("/upload")
async def upload_documents(files: List[UploadFile] = File(...)):
    """Upload PDF, DOCX, TXT, or Excel documents and incrementally index only the new files."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    saved_files: List[str] = []
    new_records: List[Dict] = []

    for upload in files:
        safe_name = Path(upload.filename or "").name
        suffix = Path(safe_name).suffix.lower()
        if not safe_name or suffix not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type: '{safe_name}'. Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS))}",
            )
        target = DATA_DIR / safe_name
        target.write_bytes(await upload.read())
        saved_files.append(safe_name)

        # Remove old chunks if overwriting an existing file
        vector_store.remove_source(safe_name)
        raw_text = extract_text(target)
        if raw_text.strip():
            new_records.append(
                {
                    "filename": safe_name,
                    "filepath": str(target),
                    "file_type": suffix,
                    "text": raw_text,
                }
            )

    new_chunks: List[Dict] = []
    if new_records:
        new_chunks = create_chunks_from_records(new_records)
        if new_chunks:
            new_embeddings = generate_embeddings([c["text"] for c in new_chunks])
            vector_store.add_chunks(new_chunks, new_embeddings)

    _sync_sqlite_documents_from_chunks()
    return {
        "message": "Upload and incremental indexing completed.",
        "uploaded": saved_files,
        "documents_indexed": len(saved_files),
        "chunks_created": len(new_chunks),
    }


@router.delete("/documents/{filename}")
def delete_document(filename: str):
    """Delete a document from data/documents and remove its vectors without re-embedding."""
    safe_name = Path(filename).name
    target = DATA_DIR / safe_name
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail=f"Document '{safe_name}' not found.")

    target.unlink()
    vector_store.remove_source(safe_name)
    _sync_sqlite_documents_from_chunks()
    return {
        "message": f"Deleted '{safe_name}'.",
        "documents_indexed": len(list_indexed_documents()),
        "chunks_created": len(vector_store.chunks),
    }
