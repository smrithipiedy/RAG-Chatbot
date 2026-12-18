"""
FastAPI Routes module.
Exposes simple REST endpoints for ingesting documents, asking questions, and viewing history.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional
from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from app.chatbot.response_generator import answer_question, stream_answer_question
from app.config import DATA_DIR
from app.database.db import list_indexed_documents, save_indexed_documents
from app.ingestion.chunker import create_chunks_from_dataframe, create_chunks_from_records
from app.ingestion.document_loader import SUPPORTED_EXTENSIONS, load_documents
from app.ingestion.pdf_parser import extract_text
from app.retrieval.embeddings import generate_embeddings
from app.retrieval.vector_store import VectorStore

router = APIRouter()
vector_store = VectorStore()
_indexing_state = {"is_indexing": False}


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


class BatchDeleteRequest(BaseModel):
    filenames: List[str]


def run_ingestion(data_dir: Path = DATA_DIR, force: bool = False) -> Dict:
    """
    Sync the vector index with `data_dir` incrementally.
    Only new/unindexed files are extracted and embedded; deleted files are removed in milliseconds.
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    current_paths = [
        p for p in sorted(data_dir.iterdir())
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    ]
    if not current_paths:
        vector_store.clear()
        save_indexed_documents({})
        return {"documents_indexed": 0, "chunks_created": 0}

    if force or (vector_store.index is None and not vector_store.load()):
        documents_df = load_documents(data_dir)
        if documents_df.empty:
            vector_store.clear()
            save_indexed_documents({})
            return {"documents_indexed": 0, "chunks_created": 0}
        chunks = create_chunks_from_dataframe(documents_df)
        embeddings = generate_embeddings([c["text"] for c in chunks])
        vector_store.build_and_save(chunks, embeddings)
        _sync_sqlite_documents_from_chunks()
        return {
            "documents_indexed": len(documents_df),
            "chunks_created": len(chunks),
        }

    current_names = {p.name for p in current_paths}
    existing_names = {c.get("source") for c in vector_store.chunks}

    removed_names = [name for name in existing_names if name and name not in current_names]
    if removed_names:
        vector_store.remove_sources(removed_names)

    missing_paths = [p for p in current_paths if p.name not in existing_names]
    if missing_paths:
        _index_uploaded_files(missing_paths)
    else:
        _sync_sqlite_documents_from_chunks()

    return {
        "documents_indexed": len(current_paths),
        "chunks_created": len(vector_store.chunks),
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


@router.post("/ask/stream")
def ask_question_stream(payload: QuestionRequest):
    """Stream answer tokens via Server-Sent Events (SSE) for instant UI responsiveness."""
    def event_generator():
        try:
            for event in stream_answer_question(
                payload.question,
                vector_store=vector_store,
                chat_history=payload.history,
            ):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'detail': str(exc)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/documents")
def get_documents():
    """List all indexed documents stored in SQLite along with indexing status."""
    return {
        "documents": list_indexed_documents(),
        "is_indexing": _indexing_state["is_indexing"],
    }


@router.get("/documents/{filename}/file")
def open_document_file(filename: str):
    """Serve an uploaded document inline so the user can view/download it from the UI."""
    safe_name = Path(filename).name
    target = DATA_DIR / safe_name
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail=f"Document '{safe_name}' not found.")
    return FileResponse(path=target, filename=safe_name, content_disposition_type="inline")


def _sync_sqlite_documents_from_chunks(pending_paths: Optional[List[Path]] = None) -> None:
    """Sync SQLite `documents` from `vector_store.chunks` plus any files still being indexed."""
    doc_counts: Dict[str, Dict] = {}
    for chunk in vector_store.chunks:
        src = chunk["source"]
        if src not in doc_counts:
            doc_counts[src] = {
                "file_type": Path(src).suffix.lower(),
                "chunk_count": 0,
            }
        doc_counts[src]["chunk_count"] += 1

    if pending_paths:
        for path in pending_paths:
            if path.name not in doc_counts:
                doc_counts[path.name] = {
                    "file_type": path.suffix.lower(),
                    "chunk_count": 0,
                }
    save_indexed_documents(doc_counts)


def _index_uploaded_files(file_paths: List[Path]) -> None:
    """Extract, chunk, embed, and add newly uploaded files incrementally to FAISS + SQLite."""
    _indexing_state["is_indexing"] = True
    try:
        saved_names = [p.name for p in file_paths]
        vector_store.remove_sources(saved_names)

        def _extract_record(path: Path) -> Optional[Dict]:
            try:
                raw_text = extract_text(path)
            except Exception:
                return None
            if not raw_text.strip():
                return None
            return {
                "filename": path.name,
                "filepath": str(path),
                "file_type": path.suffix.lower(),
                "text": raw_text,
            }

        with ThreadPoolExecutor(max_workers=min(4, len(file_paths))) as pool:
            records = [r for r in pool.map(_extract_record, file_paths) if r is not None]

        # Batch all chunks into a single length-sorted embedding call and single disk write
        if records:
            new_chunks = create_chunks_from_records(records)
            if new_chunks:
                new_embeddings = generate_embeddings([c["text"] for c in new_chunks])
                vector_store.add_chunks(new_chunks, new_embeddings)
    finally:
        _indexing_state["is_indexing"] = False
        _sync_sqlite_documents_from_chunks()


@router.post("/upload")
async def upload_documents(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
):
    """Save uploaded files immediately, register them in SQLite, and index in the background."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    saved_paths: List[Path] = []
    saved_files: List[str] = []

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
        saved_paths.append(target)
        saved_files.append(safe_name)

    _indexing_state["is_indexing"] = True
    _sync_sqlite_documents_from_chunks(pending_paths=saved_paths)
    background_tasks.add_task(_index_uploaded_files, saved_paths)
    return {
        "message": "Files uploaded. Indexing in background.",
        "uploaded": saved_files,
        "is_indexing": True,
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


@router.post("/documents/delete-batch")
def delete_documents_batch(payload: BatchDeleteRequest):
    """Delete multiple documents in one pass without re-embedding remaining files."""
    removed: List[str] = []
    for raw_name in payload.filenames:
        safe_name = Path(raw_name).name
        target = DATA_DIR / safe_name
        if target.exists() and target.is_file():
            target.unlink()
            removed.append(safe_name)

    if removed:
        vector_store.remove_sources(removed)
        _sync_sqlite_documents_from_chunks()

    return {
        "message": f"Deleted {len(removed)} document(s).",
        "removed": removed,
        "documents_indexed": len(list_indexed_documents()),
        "chunks_created": len(vector_store.chunks),
    }
