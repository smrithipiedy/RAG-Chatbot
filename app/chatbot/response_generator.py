"""
Response Generator module.
Connects Query Processing -> Semantic Retrieval -> Reranking -> LLM -> Answer + Source Citations.
"""

import re
from typing import Dict, List

from app.chatbot.llm import generate_answer
from app.chatbot.prompt_builder import build_prompt
from app.chatbot.query_processor import build_vocabulary, process_query
from app.config import MIN_SIMILARITY_SCORE, TOP_K
from app.database.db import save_chat_turn
from app.retrieval.reranker import rerank_chunks
from app.retrieval.semantic_search import retrieve_relevant_chunks
from app.retrieval.vector_store import VectorStore

NO_CONTEXT_MESSAGE = (
    "I cannot answer this question because the provided documents do not contain "
    "relevant information."
)

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has",
    "have", "how", "in", "is", "it", "of", "on", "or", "that", "the", "this",
    "to", "was", "what", "when", "where", "which", "who", "why", "with",
}


def extract_relevant_excerpt(
    chunk_text: str,
    question: str,
    answer: str,
    max_length: int = 220,
) -> str:
    """
    Find the sentence or short window inside `chunk_text` that best matches
    the answer and question, so citations point to the exact relevant area.
    """
    if len(chunk_text) <= max_length:
        return chunk_text

    # Build keywords from both the generated answer and the user's question
    combined = f"{answer} {question}".lower()
    keywords = {
        word for word in re.findall(r"\b\w+\b", combined)
        if len(word) > 1 and word not in STOP_WORDS
    }

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", chunk_text) if s.strip()]
    if not sentences:
        return chunk_text[:max_length] + "..."

    # Pick the sentence with the highest keyword overlap
    best_sentence = sentences[0]
    best_score = -1
    for sentence in sentences:
        sentence_words = set(re.findall(r"\b\w+\b", sentence.lower()))
        score = len(keywords & sentence_words)
        if score > best_score:
            best_score = score
            best_sentence = sentence

    if len(best_sentence) <= max_length:
        return best_sentence

    # If the best sentence itself is long, center a window around the first matched word
    lower_sentence = best_sentence.lower()
    match_pos = 0
    for word in keywords:
        idx = lower_sentence.find(word)
        if idx != -1:
            match_pos = idx
            break

    start = max(0, match_pos - max_length // 3)
    end = min(len(best_sentence), start + max_length)
    snippet = best_sentence[start:end].strip()
    if start > 0:
        snippet = "..." + snippet
    if end < len(best_sentence):
        snippet = snippet + "..."
    return snippet


def answer_question(
    question: str,
    vector_store: VectorStore,
    top_k: int = TOP_K,
    min_score: float = MIN_SIMILARITY_SCORE,
    save_history: bool = True,
) -> Dict:
    """
    Run the full RAG question-answering flow and return the answer with source citations.
    Never uses outside knowledge when no relevant document chunks are found.
    """
    if not vector_store.chunks:
        vector_store.load()

    vocabulary = build_vocabulary(vector_store.chunks)
    cleaned_question = process_query(question, vocabulary=vocabulary)
    if not cleaned_question:
        return {"answer": "Please enter a valid question.", "sources": []}

    # Step 1: Semantic retrieval
    retrieved = retrieve_relevant_chunks(
        cleaned_question,
        vector_store=vector_store,
        top_k=top_k,
        min_score=min_score,
    )

    # Guardrail: Refuse to answer if no relevant context exists in the documents
    if not retrieved:
        if save_history:
            save_chat_turn(cleaned_question, NO_CONTEXT_MESSAGE, [])
        return {"answer": NO_CONTEXT_MESSAGE, "sources": []}

    # Step 2: Rerank chunks
    reranked = rerank_chunks(cleaned_question, retrieved)

    # Step 3: Build strict document-only prompt and call LLM
    prompt = build_prompt(cleaned_question, reranked)
    answer = generate_answer(prompt)

    # Step 4: Format source citations with the exact matching excerpt
    sources: List[Dict] = [
        {
            "source": chunk["source"],
            "chunk_index": chunk["chunk_index"],
            "score": chunk["score"],
            "excerpt": extract_relevant_excerpt(chunk["text"], cleaned_question, answer),
        }
        for chunk in reranked
    ]

    if save_history:
        save_chat_turn(cleaned_question, answer, sources)

    return {"answer": answer, "sources": sources}
