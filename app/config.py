"""
Configuration settings for the Groq LLM-Integrated RAG Chatbot.
Loads values from the .env file so everything is easy to change in one place.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Base project directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Document and storage paths
DATA_DIR = BASE_DIR / os.getenv("DATA_DIR", "data/documents")
DB_PATH = BASE_DIR / os.getenv("DB_PATH", "data/rag_chatbot.db")
FAISS_INDEX_PATH = BASE_DIR / os.getenv("FAISS_INDEX_PATH", "data/faiss_index.bin")
CHUNKS_STORE_PATH = BASE_DIR / os.getenv("CHUNKS_STORE_PATH", "data/chunks.pkl")

# Embedding model name (Sentence Transformers)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")

# Text chunking settings (measured in words)
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "250"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "60"))

# Retrieval settings
TOP_K = int(os.getenv("TOP_K", "5"))
MIN_SIMILARITY_SCORE = float(os.getenv("MIN_SIMILARITY_SCORE", "0.48"))

# Groq LLM settings
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_FALLBACK_MODEL = os.getenv("GROQ_FALLBACK_MODEL", "openai/gpt-oss-20b").strip()
MAX_HISTORY_TURNS = int(os.getenv("MAX_HISTORY_TURNS", "5"))
