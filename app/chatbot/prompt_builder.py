"""
Prompt Builder module.
Builds a strict prompt so the LLM answers ONLY from the retrieved document context.
"""

from typing import Dict, List


SYSTEM_INSTRUCTIONS = """You are a strict document-only assistant.
Rules you MUST follow:
1. Answer the user's question ONLY using the Context provided below.
2. Do NOT use your personal knowledge, training data, or assumptions.
3. If the answer is not clearly stated in the Context, reply exactly with:
   "I cannot answer this question because the provided documents do not contain that information."
4. Mention the source filename(s) when answering.
5. If the Context contains relevant information from multiple different documents (for example, different companies, projects, or policies) and the user's question is general or ambiguous, clearly present the answer from EACH relevant document separately with its source filename."""


def build_prompt(question: str, context_chunks: List[Dict]) -> str:
    """Combine system rules, retrieved context chunks, and the user's question."""
    context_sections = []
    for i, chunk in enumerate(context_chunks, start=1):
        context_sections.append(
            f"[Source {i}: {chunk['source']} | Chunk {chunk['chunk_index']}]\n{chunk['text']}"
        )

    context_text = "\n\n".join(context_sections)

    prompt = (
        f"{SYSTEM_INSTRUCTIONS}\n\n"
        f"Context:\n{context_text}\n\n"
        f"User Question: {question}\n\n"
        f"Answer:"
    )
    return prompt
