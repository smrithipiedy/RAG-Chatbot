"""
Main FastAPI application entry point.
Initializes the SQLite database, builds the vector index on startup if needed,
and mounts the API routes.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.api.routes import router, run_ingestion, vector_store
from app.database.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run startup tasks before serving requests."""
    init_db()
    if not vector_store.load():
        run_ingestion()
    yield


app = FastAPI(
    title="Document Retrieval RAG Chatbot",
    description="A beginner-friendly RAG chatbot that answers strictly from your documents.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(router)
