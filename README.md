# Document Retrieval RAG Chatbot

A beginner-friendly **Retrieval-Augmented Generation (RAG)** chatbot built with Python. It answers questions **strictly from your provided documents** (PDF, DOCX, and TXT) with source citations, and refuses to answer questions outside the provided data.

## Workflow

1. **PDF / DOCX / TXT Documents** (`data/documents/`)
2. **Document Ingestion** (`app/ingestion/document_loader.py` using Pandas)
3. **Text Extraction** (`app/ingestion/pdf_parser.py` using PyMuPDF & `python-docx`)
4. **Text Cleaning** (`app/ingestion/text_processor.py`)
5. **Text Chunking** (`app/ingestion/chunker.py`)
6. **Embedding Generation** (`app/retrieval/embeddings.py` using Sentence Transformers)
7. **Vector Database** (`app/retrieval/vector_store.py` using FAISS + SQLite metadata in `app/database/db.py`)
8. **User Question -> Query Processing** (`app/chatbot/query_processor.py`)
9. **Semantic Retrieval & Reranking** (`app/retrieval/semantic_search.py`, `app/retrieval/reranker.py`)
10. **Relevant Context -> Strict Prompt** (`app/chatbot/prompt_builder.py`)
11. **LLM Answer Generation** (`app/chatbot/llm.py` via Groq API)
12. **Answer + Source Citations** (`app/chatbot/response_generator.py`)

## Setup

1. Activate your virtual environment and install dependencies:
   ```powershell
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Add your **Groq API key** to `.env`:
   ```env
   GROQ_API_KEY=gsk_...
   GROQ_MODEL=openai/gpt-oss-20b
   ```

3. Put your `.pdf`, `.docx`, or `.txt` files inside `data/documents/`.

## Run the App

Start the **FastAPI** backend:
```powershell
uvicorn app.main:app --reload
```

In a second terminal, start the **Streamlit** chatbot UI:
```powershell
streamlit run app/streamlit_app.py
```

## Run Tests

```powershell
pytest
```
