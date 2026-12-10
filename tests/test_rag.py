"""
Pytest suite for the Document Retrieval RAG Chatbot.
Tests ingestion, chunking, vector retrieval, strict no-outside-knowledge guardrails,
SQLite persistence, and FastAPI routes.
"""

from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.chatbot.prompt_builder import build_prompt
from app.chatbot.query_processor import build_vocabulary, process_query
from app.chatbot.response_generator import (
    NO_CONTEXT_MESSAGE,
    answer_question,
    extract_relevant_excerpt,
)
from app.database.db import (
    get_chat_history,
    init_db,
    list_indexed_documents,
    save_chat_turn,
    save_indexed_documents,
)
from app.ingestion.chunker import chunk_text, create_chunks_from_dataframe
from app.ingestion.document_loader import load_documents
from app.ingestion.text_processor import clean_text
from app.main import app
from app.retrieval.embeddings import generate_embeddings
from app.retrieval.vector_store import VectorStore


def test_clean_and_chunk_text():
    raw = "Hello   world!\r\n\r\n\r\nThis\tis   a   test document."
    cleaned = clean_text(raw)
    assert "   " not in cleaned
    assert "\t" not in cleaned

    words_text = " ".join(f"word{i}" for i in range(50))
    chunks = chunk_text(words_text, chunk_size=20, chunk_overlap=5)
    assert len(chunks) == 3
    assert chunks[0].startswith("word0")


def test_load_documents_and_build_chunks(tmp_path: Path):
    sample_file = tmp_path / "policy.txt"
    sample_file.write_text("Employees get 20 days of annual leave per year.", encoding="utf-8")

    df = load_documents(tmp_path)
    assert len(df) == 1
    assert df.iloc[0]["filename"] == "policy.txt"

    chunks = create_chunks_from_dataframe(df, chunk_size=50, chunk_overlap=10)
    assert len(chunks) == 1
    assert chunks[0]["source"] == "policy.txt"


def test_sqlite_database_roundtrip(tmp_path: Path):
    db_file = tmp_path / "test.db"
    init_db(db_file)

    save_indexed_documents(
        {"policy.txt": {"file_type": ".txt", "chunk_count": 2}},
        db_path=db_file,
    )
    docs = list_indexed_documents(db_path=db_file)
    assert len(docs) == 1
    assert docs[0]["filename"] == "policy.txt"

    save_chat_turn(
        "What is the leave policy?",
        "Employees get 20 days of annual leave.",
        [{"source": "policy.txt", "chunk_index": 0, "score": 0.9, "excerpt": "..."}],
        db_path=db_file,
    )
    history = get_chat_history(db_path=db_file)
    assert len(history) == 1
    assert history[0]["sources"][0]["source"] == "policy.txt"


def test_strict_out_of_scope_refusal(tmp_path: Path):
    """Unrelated questions must be refused without calling the LLM."""
    chunks = [
        {
            "chunk_id": "policy.txt::chunk_0",
            "source": "policy.txt",
            "chunk_index": 0,
            "text": "Employees must submit leave requests through the HR portal.",
        }
    ]
    embeddings = generate_embeddings([c["text"] for c in chunks])
    store = VectorStore(
        index_path=tmp_path / "index.bin",
        chunks_path=tmp_path / "chunks.pkl",
    )
    store.build_and_save(chunks, embeddings)

    with patch("app.chatbot.response_generator.generate_answer") as mock_llm:
        result = answer_question(
            "Who won the 2022 FIFA World Cup?",
            vector_store=store,
            min_score=0.35,
            save_history=False,
        )
        mock_llm.assert_not_called()
        assert result["answer"] == NO_CONTEXT_MESSAGE
        assert result["sources"] == []


def test_in_scope_question_returns_answer_and_citations(tmp_path: Path):
    chunks = [
        {
            "chunk_id": "policy.txt::chunk_0",
            "source": "policy.txt",
            "chunk_index": 0,
            "text": "Employees must submit leave requests through the HR portal.",
        }
    ]
    embeddings = generate_embeddings([c["text"] for c in chunks])
    store = VectorStore(
        index_path=tmp_path / "index.bin",
        chunks_path=tmp_path / "chunks.pkl",
    )
    store.build_and_save(chunks, embeddings)

    with patch(
        "app.chatbot.response_generator.generate_answer",
        return_value="Leave requests must be submitted through the HR portal (policy.txt).",
    ):
        result = answer_question(
            "How do employees submit leave requests?",
            vector_store=store,
            min_score=0.25,
            save_history=False,
        )

    assert "HR portal" in result["answer"]
    assert len(result["sources"]) == 1
    assert result["sources"][0]["source"] == "policy.txt"


def test_prompt_builder_enforces_context_only():
    prompt = build_prompt(
        "What is the attendance policy?",
        [{"source": "company_policy.txt", "chunk_index": 0, "text": "Report to work on time."}],
    )
    assert "ONLY using the Context" in prompt
    assert "company_policy.txt" in prompt


def test_fastapi_health_endpoint():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_extract_relevant_excerpt_points_to_exact_sentence():
    long_chunk = (
        "This internship emphasized software engineering practices, system reliability, "
        "problem solving, and backend development for AI applications across many weeks "
        "of collaborative team projects and code reviews. "
        "FlyRank AI is a mid-sized company with 51-200 employees."
    )
    excerpt = extract_relevant_excerpt(
        long_chunk,
        question="How many employees does FlyRank AI have?",
        answer="FlyRank AI is a mid-sized company with 51-200 employees.",
    )
    assert "51-200 employees" in excerpt


def test_multi_document_diverse_retrieval(tmp_path: Path):
    """
    When multiple documents match a general question, retrieval must include
    chunks from each matching document rather than letting one document take all slots.
    """
    chunks = [
        {
            "chunk_id": "handbook.txt::chunk_0",
            "source": "handbook.txt",
            "chunk_index": 0,
            "text": "Nexora Technologies is a software company with 150 employees.",
        },
        {
            "chunk_id": "handbook.txt::chunk_1",
            "source": "handbook.txt",
            "chunk_index": 1,
            "text": "Nexora Technologies employees work in engineering and product teams.",
        },
        {
            "chunk_id": "handbook.txt::chunk_2",
            "source": "handbook.txt",
            "chunk_index": 2,
            "text": "Nexora Technologies company headquarters and employee directory.",
        },
        {
            "chunk_id": "report.docx::chunk_0",
            "source": "report.docx",
            "chunk_index": 0,
            "text": "FlyRank AI is a mid-sized company with 51-200 employees.",
        },
    ]
    embeddings = generate_embeddings([c["text"] for c in chunks])
    store = VectorStore(
        index_path=tmp_path / "index.bin",
        chunks_path=tmp_path / "chunks.pkl",
    )
    store.build_and_save(chunks, embeddings)

    with patch(
        "app.chatbot.response_generator.generate_answer",
        return_value="Nexora has 150 employees (handbook.txt) and FlyRank AI has 51-200 employees (report.docx).",
    ):
        result = answer_question(
            "How many employees does the company have?",
            vector_store=store,
            top_k=3,
            min_score=0.25,
            save_history=False,
        )

    cited_sources = {src["source"] for src in result["sources"]}
    assert "handbook.txt" in cited_sources
    assert "report.docx" in cited_sources


def test_query_processor_fixes_typos_from_document_vocabulary():
    chunks = [{"text": "Nexora is a software company with annual leave policies."}]
    vocab = build_vocabulary(chunks)
    assert process_query("what is the comapny about", vocabulary=vocab) == "what is the company about"
    assert process_query("who won the fifa world cup", vocabulary=vocab) == "who won the fifa world cup"
