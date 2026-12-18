"""
Pytest suite for the Phase 1 Document Retrieval Chatbot (No LLM).
Tests ingestion, chunking, vector retrieval, strict out-of-scope refusal,
extractive answers, typo correction, multi-document retrieval, SQLite persistence,
and FastAPI routes.
"""

from pathlib import Path
from fastapi.testclient import TestClient

from app.chatbot.prompt_builder import build_rag_messages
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

    words_text = ". ".join(f"This is sentence number {i} in the test document" for i in range(6)) + "."
    chunks = chunk_text(words_text, chunk_size=20, chunk_overlap=5)
    assert len(chunks) >= 2
    assert chunks[0].startswith("This is sentence number 0")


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
    """Unrelated questions must be refused with NO_CONTEXT_MESSAGE."""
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

    result = answer_question(
        "Who won the 2022 FIFA World Cup?",
        vector_store=store,
        min_score=0.35,
        save_history=False,
    )
    assert result["answer"] == NO_CONTEXT_MESSAGE
    assert result["sources"] == []


def test_in_scope_question_returns_extractive_answer_and_citations(tmp_path: Path):
    chunks = [
        {
            "chunk_id": "policy.txt::chunk_0",
            "source": "policy.txt",
            "chunk_index": 0,
            "text": "Office hours start at 9 AM. Employees must submit leave requests through the HR portal.",
        }
    ]
    embeddings = generate_embeddings([c["text"] for c in chunks])
    store = VectorStore(
        index_path=tmp_path / "index.bin",
        chunks_path=tmp_path / "chunks.pkl",
    )
    store.build_and_save(chunks, embeddings)

    result = answer_question(
        "How do employees submit leave requests?",
        vector_store=store,
        min_score=0.25,
        save_history=False,
        use_llm=False,
    )

    assert "HR portal" in result["answer"]
    assert "policy.txt" in result["answer"]
    assert len(result["sources"]) == 1
    assert result["sources"][0]["source"] == "policy.txt"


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
    When multiple documents match a general question, both documents must appear
    in the extractive answer and source citations.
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

    result = answer_question(
        "How many employees does the company have?",
        vector_store=store,
        top_k=3,
        min_score=0.25,
        save_history=False,
        use_llm=False,
    )

    cited_sources = {src["source"] for src in result["sources"]}
    assert "handbook.txt" in cited_sources
    assert "report.docx" in cited_sources
    assert "150 employees" in result["answer"]
    assert "51-200 employees" in result["answer"]


def test_query_processor_fixes_typos_from_document_vocabulary():
    chunks = [{"text": "Nexora is a software company with annual leave policies."}]
    vocab = build_vocabulary(chunks)
    assert process_query("what is the comapny about", vocabulary=vocab) == "what is the company about"
    assert process_query("who won the fifa world cup", vocabulary=vocab) == "who won the fifa world cup"


def test_lost_laptop_ranks_incident_reporting_above_onboarding(tmp_path: Path):
    chunks = [
        {
            "chunk_id": "handbook.pdf::chunk_3",
            "source": "handbook.pdf",
            "chunk_index": 3,
            "text": "Every employee gets a company laptop on the first day. Laptops are refreshed every 4 years.",
        },
        {
            "chunk_id": "handbook.pdf::chunk_4",
            "source": "handbook.pdf",
            "chunk_index": 4,
            "text": "Suspected phishing emails, lost laptops or data leaks must be reported to the IT security team within 1 hour.",
        },
    ]
    embeddings = generate_embeddings([c["text"] for c in chunks])
    store = VectorStore(
        index_path=tmp_path / "index.bin",
        chunks_path=tmp_path / "chunks.pkl",
    )
    store.build_and_save(chunks, embeddings)

    result = answer_question(
        "what if i lose my laptop, what to do",
        vector_store=store,
        top_k=3,
        min_score=0.25,
        save_history=False,
        use_llm=False,
    )
    assert "reported to the IT security team within 1 hour" in result["answer"]


def test_out_of_scope_ai_questions_are_refused(tmp_path: Path):
    chunks = [
        {
            "chunk_id": "report.pdf::chunk_0",
            "source": "report.pdf",
            "chunk_index": 0,
            "text": "The Document Retrieval RAG Chatbot is designed to answer strictly from local documents.",
        }
    ]
    embeddings = generate_embeddings([c["text"] for c in chunks])
    store = VectorStore(
        index_path=tmp_path / "index.bin",
        chunks_path=tmp_path / "chunks.pkl",
    )
    store.build_and_save(chunks, embeddings)

    for q in ["how does chatgpt work", "is this how anthropic designs their bots"]:
        result = answer_question(q, vector_store=store, save_history=False)
        assert result["answer"] == NO_CONTEXT_MESSAGE
        assert result["sources"] == []


def test_prompt_builder_includes_history_and_context():
    chunks = [
        {
            "chunk_id": "policy.txt::chunk_0",
            "source": "policy.txt",
            "chunk_index": 0,
            "score": 0.85,
            "text": "Employees get 20 days of annual leave.",
        }
    ]
    history = [
        {"role": "user", "content": "Tell me about leave."},
        {"role": "assistant", "content": "Annual leave is 20 days."},
    ]
    messages = build_rag_messages("How many days?", chunks, chat_history=history)
    assert messages[0]["role"] == "system"
    assert messages[1]["content"] == "Tell me about leave."
    assert messages[2]["content"] == "Annual leave is 20 days."
    assert "policy.txt" in messages[-1]["content"]
    assert "How many days?" in messages[-1]["content"]


def test_llm_contextual_followup_and_structured_answer(tmp_path: Path, monkeypatch):
    chunks = [
        {
            "chunk_id": "handbook.pdf::chunk_0",
            "source": "handbook.pdf",
            "chunk_index": 0,
            "text": "Lost laptops must be reported to the IT security team within 1 hour.",
        }
    ]
    embeddings = generate_embeddings([c["text"] for c in chunks])
    store = VectorStore(
        index_path=tmp_path / "index.bin",
        chunks_path=tmp_path / "chunks.pkl",
    )
    store.build_and_save(chunks, embeddings)

    monkeypatch.setattr("app.chatbot.response_generator.is_llm_configured", lambda: True)
    monkeypatch.setattr(
        "app.chatbot.response_generator.contextualize_query",
        lambda q, hist: "How long do I have to report a lost laptop?",
    )
    monkeypatch.setattr(
        "app.chatbot.response_generator.generate_llm_answer",
        lambda msgs: "- Report a lost laptop to **IT security** within **1 hour** `[handbook.pdf]`.",
    )

    history = [
        {"role": "user", "content": "What if I lose my laptop?"},
        {"role": "assistant", "content": "You must report it to IT security."},
    ]
    result = answer_question(
        "How long do I have to report it?",
        vector_store=store,
        min_score=0.25,
        save_history=False,
        chat_history=history,
    )
    assert "1 hour" in result["answer"]
    assert len(result["sources"]) == 1
    assert result["sources"][0]["source"] == "handbook.pdf"


def test_llm_refusal_clears_sources(tmp_path: Path, monkeypatch):
    chunks = [
        {
            "chunk_id": "policy.txt::chunk_0",
            "source": "policy.txt",
            "chunk_index": 0,
            "text": "Office hours start at 9 AM.",
        }
    ]
    embeddings = generate_embeddings([c["text"] for c in chunks])
    store = VectorStore(
        index_path=tmp_path / "index.bin",
        chunks_path=tmp_path / "chunks.pkl",
    )
    store.build_and_save(chunks, embeddings)

    monkeypatch.setattr("app.chatbot.response_generator.is_llm_configured", lambda: True)
    monkeypatch.setattr(
        "app.chatbot.response_generator.generate_llm_answer",
        lambda msgs: NO_CONTEXT_MESSAGE,
    )

    result = answer_question(
        "When do office hours end?",
        vector_store=store,
        min_score=0.25,
        save_history=False,
    )
    assert result["answer"] == NO_CONTEXT_MESSAGE
    assert result["sources"] == []


def test_session_isolation_keeps_user_files_private(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("app.api.routes.DATA_DIR", tmp_path / "documents")
    from app.api import routes

    routes._sessions.clear()
    client = TestClient(app)

    # User A uploads a private file
    upload_res = client.post(
        "/upload",
        headers={"X-Session-Id": "user-alpha"},
        files=[("files", ("secret_a.txt", b"Alpha project budget is 90000 USD.", "text/plain"))],
    )
    assert upload_res.status_code == 200

    # User A sees secret_a.txt; User B sees 0 documents and cannot open User A's file
    docs_a = client.get("/documents", headers={"X-Session-Id": "user-alpha"}).json()["documents"]
    docs_b = client.get("/documents", headers={"X-Session-Id": "user-beta"}).json()["documents"]
    assert [d["filename"] for d in docs_a] == ["secret_a.txt"]
    assert docs_b == []

    file_b = client.get("/documents/secret_a.txt/file", params={"session_id": "user-beta"})
    assert file_b.status_code == 404

    # User B asking about Alpha gets refused
    ask_b = client.post(
        "/ask",
        headers={"X-Session-Id": "user-beta"},
        json={"question": "What is the Alpha project budget?"},
    ).json()
    assert ask_b["answer"] == NO_CONTEXT_MESSAGE
