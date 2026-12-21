"""
FastAPI Routes module.
Exposes REST endpoints for ingesting, uploading, deleting, and querying documents
with strict per-user session isolation (`X-Session-Id`).
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional
from fastapi import APIRouter, File, Header, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from app.chatbot.llm import LLMRateLimitError
from app.chatbot.response_generator import answer_question, stream_answer_question
from app.config import DATA_DIR, DB_PATH
from app.database.db import init_db, list_indexed_documents, save_indexed_documents
from app.ingestion.chunker import create_chunks_from_records
from app.ingestion.document_loader import SUPPORTED_EXTENSIONS
from app.ingestion.pdf_parser import extract_text
from app.retrieval.embeddings import generate_embeddings
from app.retrieval.vector_store import VectorStore

router = APIRouter()
vector_store = VectorStore()
_sessions: Dict[str, Dict] = {}


def _sanitize_session_id(raw_id: Optional[str]) -> str:
    """Keep only safe characters for session directory names."""
    if not raw_id:
        return "default"
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", raw_id)[:64]
    return cleaned or "default"


def _get_session_ctx(session_id: Optional[str]) -> Dict:
    """Return isolated docs_dir, db_path, vector_store, and indexing flag for `session_id`."""
    sid = _sanitize_session_id(session_id)
    if sid in _sessions:
        return _sessions[sid]

    if sid == "default":
        ctx = {
            "id": sid,
            "docs_dir": DATA_DIR,
            "db_path": DB_PATH,
            "vector_store": vector_store,
            "is_indexing": False,
        }
    else:
        base = DATA_DIR.parent / "sessions" / sid
        docs_dir = base / "documents"
        docs_dir.mkdir(parents=True, exist_ok=True)
        db_path = base / "rag_chatbot.db"
        init_db(db_path)
        store = VectorStore(
            index_path=base / "faiss_index.bin",
            chunks_path=base / "chunks.pkl",
        )
        store.load()
        ctx = {
            "id": sid,
            "docs_dir": docs_dir,
            "db_path": db_path,
            "vector_store": store,
            "is_indexing": False,
        }

    _sessions[sid] = ctx
    return ctx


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


def _sync_sqlite_documents(ctx: Dict, pending_paths: Optional[List[Path]] = None) -> None:
    """Sync a session's SQLite `documents` table from its chunks plus pending uploads."""
    doc_counts: Dict[str, Dict] = {}
    for chunk in ctx["vector_store"].chunks:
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
    save_indexed_documents(doc_counts, db_path=ctx["db_path"])


def _index_files_for_session(ctx: Dict, file_paths: List[Path]) -> None:
    """Extract, chunk, embed, and add newly uploaded files to this session's FAISS + SQLite."""
    ctx["is_indexing"] = True
    store: VectorStore = ctx["vector_store"]
    try:
        saved_names = [p.name for p in file_paths]
        if store.chunks:
            store.remove_sources(saved_names)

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

        if records:
            new_chunks = create_chunks_from_records(records)
            if new_chunks:
                new_embeddings = generate_embeddings([c["text"] for c in new_chunks])
                store.add_chunks(new_chunks, new_embeddings)
    finally:
        ctx["is_indexing"] = False
        _sync_sqlite_documents(ctx)


def run_ingestion(
    data_dir: Optional[Path] = None,
    force: bool = False,
    session_id: Optional[str] = None,
) -> Dict:
    """Sync a session's vector index with its document directory incrementally."""
    ctx = _get_session_ctx(session_id)
    target_dir = Path(data_dir) if data_dir else ctx["docs_dir"]
    store: VectorStore = ctx["vector_store"]
    target_dir.mkdir(parents=True, exist_ok=True)

    current_paths = [
        p for p in sorted(target_dir.iterdir())
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    ]
    if not current_paths:
        store.clear()
        save_indexed_documents({}, db_path=ctx["db_path"])
        return {"documents_indexed": 0, "chunks_created": 0}

    if force or (store.index is None and not store.load()):
        store.clear()
        _index_files_for_session(ctx, current_paths)
        return {
            "documents_indexed": len(current_paths),
            "chunks_created": len(store.chunks),
        }

    current_names = {p.name for p in current_paths}
    existing_names = {c.get("source") for c in store.chunks}

    removed_names = [name for name in existing_names if name and name not in current_names]
    if removed_names:
        store.remove_sources(removed_names)

    missing_paths = [p for p in current_paths if p.name not in existing_names]
    if missing_paths:
        _index_files_for_session(ctx, missing_paths)
    else:
        _sync_sqlite_documents(ctx)

    return {
        "documents_indexed": len(current_paths),
        "chunks_created": len(store.chunks),
    }


@router.get("/health")
def health_check():
    """Simple health check endpoint."""
    return {"status": "ok"}


@router.post("/ingest")
def ingest_documents(x_session_id: Optional[str] = Header(default=None)):
    """Sync all documents in the caller's session directory."""
    try:
        summary = run_ingestion(session_id=x_session_id)
        return {"message": "Ingestion completed.", **summary}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/ask", response_model=AnswerResponse)
def ask_question(
    payload: QuestionRequest,
    x_session_id: Optional[str] = Header(default=None),
):
    """Answer a question strictly from the caller's session documents."""
    try:
        ctx = _get_session_ctx(x_session_id)
        return answer_question(
            payload.question,
            vector_store=ctx["vector_store"],
            chat_history=payload.history,
            save_history=False,
        )
    except LLMRateLimitError as exc:
        return {"answer": str(exc), "sources": []}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/ask/stream")
def ask_question_stream(
    payload: QuestionRequest,
    x_session_id: Optional[str] = Header(default=None),
):
    """Stream answer tokens via Server-Sent Events (SSE) for the caller's session."""
    ctx = _get_session_ctx(x_session_id)

    def event_generator():
        try:
            for event in stream_answer_question(
                payload.question,
                vector_store=ctx["vector_store"],
                chat_history=payload.history,
            ):
                yield f"data: {json.dumps(event)}\n\n"
        except LLMRateLimitError as exc:
            yield f"data: {json.dumps({'type': 'done', 'answer': str(exc), 'sources': []})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'detail': str(exc)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/documents")
def get_documents(x_session_id: Optional[str] = Header(default=None)):
    """List indexed documents for the caller's session."""
    ctx = _get_session_ctx(x_session_id)
    return {
        "documents": list_indexed_documents(db_path=ctx["db_path"]),
        "is_indexing": ctx["is_indexing"],
    }


@router.get("/documents/{filename}/file")
def open_document_file(
    filename: str,
    session_id: Optional[str] = Query(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    """Serve an uploaded document inline from the caller's isolated session directory."""
    ctx = _get_session_ctx(session_id or x_session_id)
    safe_name = Path(filename).name
    target = ctx["docs_dir"] / safe_name
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail=f"Document '{safe_name}' not found.")
    return FileResponse(path=target, filename=safe_name, content_disposition_type="inline")


@router.post("/upload")
async def upload_documents(
    files: List[UploadFile] = File(...),
    x_session_id: Optional[str] = Header(default=None),
):
    """Save uploaded files to the caller's session and index them immediately."""
    ctx = _get_session_ctx(x_session_id)
    docs_dir: Path = ctx["docs_dir"]
    docs_dir.mkdir(parents=True, exist_ok=True)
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
        target = docs_dir / safe_name
        target.write_bytes(await upload.read())
        saved_paths.append(target)
        saved_files.append(safe_name)

    await run_in_threadpool(_index_files_for_session, ctx, saved_paths)
    return {
        "message": "Files uploaded and indexed.",
        "uploaded": saved_files,
        "documents": list_indexed_documents(db_path=ctx["db_path"]),
        "is_indexing": False,
    }


@router.delete("/documents/{filename}")
def delete_document(
    filename: str,
    x_session_id: Optional[str] = Header(default=None),
):
    """Delete a document from the caller's session directory and update its vector index."""
    ctx = _get_session_ctx(x_session_id)
    safe_name = Path(filename).name
    target = ctx["docs_dir"] / safe_name
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail=f"Document '{safe_name}' not found.")

    target.unlink()
    ctx["vector_store"].remove_source(safe_name)
    _sync_sqlite_documents(ctx)
    return {
        "message": f"Deleted '{safe_name}'.",
        "documents_indexed": len(list_indexed_documents(db_path=ctx["db_path"])),
        "chunks_created": len(ctx["vector_store"].chunks),
    }


@router.post("/documents/delete-batch")
def delete_documents_batch(
    payload: BatchDeleteRequest,
    x_session_id: Optional[str] = Header(default=None),
):
    """Delete multiple documents from the caller's session in one pass."""
    ctx = _get_session_ctx(x_session_id)
    removed: List[str] = []
    for raw_name in payload.filenames:
        safe_name = Path(raw_name).name
        target = ctx["docs_dir"] / safe_name
        if target.exists() and target.is_file():
            target.unlink()
            removed.append(safe_name)

    if removed:
        ctx["vector_store"].remove_sources(removed)
        _sync_sqlite_documents(ctx)

    return {
        "message": f"Deleted {len(removed)} document(s).",
        "removed": removed,
        "documents_indexed": len(list_indexed_documents(db_path=ctx["db_path"])),
        "chunks_created": len(ctx["vector_store"].chunks),
    }
