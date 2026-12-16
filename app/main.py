"""
Main FastAPI application entry point.
Initializes the SQLite database, builds the vector index on startup if needed,
and mounts the API routes.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router, run_ingestion, vector_store
from app.database.db import init_db
from app.retrieval.embeddings import get_embedding_model


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run startup tasks before serving requests."""
    init_db()
    get_embedding_model()
    if not vector_store.load():
        run_ingestion()
    yield


app = FastAPI(
    title="Document Retrieval RAG Chatbot",
    description="A beginner-friendly RAG chatbot that answers strictly from your documents.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
