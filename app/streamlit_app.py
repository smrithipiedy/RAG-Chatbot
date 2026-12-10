"""
Streamlit Chatbot Interface.
Connects to the FastAPI backend to ingest documents and chat with source citations.
"""

import requests
import streamlit as st

API_URL = "http://127.0.0.1:8000"

st.set_page_config(page_title="Document RAG Chatbot", page_icon="📄", layout="centered")
st.title("📄 Document Retrieval RAG Chatbot")
st.caption("Answers strictly from your uploaded PDF, DOCX, and TXT documents.")

# Sidebar: document management
with st.sidebar:
    st.header("Documents")
    if st.button("🔄 Re-index Documents"):
        try:
            res = requests.post(f"{API_URL}/ingest", timeout=60)
            res.raise_for_status()
            info = res.json()
            st.success(
                f"Indexed {info['documents_indexed']} document(s) "
                f"into {info['chunks_created']} chunk(s)."
            )
        except requests.RequestException as exc:
            st.error(f"Could not reach backend at {API_URL}: {exc}")

    try:
        docs_res = requests.get(f"{API_URL}/documents", timeout=10)
        if docs_res.ok:
            docs = docs_res.json().get("documents", [])
            if docs:
                st.write("Indexed files:")
                for doc in docs:
                    st.write(f"- `{doc['filename']}` ({doc['chunk_count']} chunks)")
            else:
                st.info("No documents indexed yet. Add files to `data/documents/`.")
    except requests.RequestException:
        st.warning("Start the FastAPI backend first to see indexed documents.")

# Initialize chat history in Streamlit session state
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display previous messages
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("sources"):
            with st.expander("View Source Citations"):
                for src in msg["sources"]:
                    st.markdown(
                        f"**{src['source']}** (chunk {src['chunk_index']}, score: `{src['score']}`)\n\n"
                        f"> {src['excerpt']}"
                    )

# Chat input box
if prompt := st.chat_input("Ask a question about your documents..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Searching documents and generating answer..."):
            try:
                res = requests.post(f"{API_URL}/ask", json={"question": prompt}, timeout=60)
                if not res.ok:
                    detail = res.json().get("detail", res.text)
                    answer = f"Backend error ({res.status_code}): {detail}"
                    sources = []
                else:
                    data = res.json()
                    answer = data["answer"]
                    sources = data.get("sources", [])
            except requests.RequestException as exc:
                answer = f"Error connecting to backend: {exc}"
                sources = []

        st.markdown(answer)
        if sources:
            with st.expander("View Source Citations"):
                for src in sources:
                    st.markdown(
                        f"**{src['source']}** (chunk {src['chunk_index']}, score: `{src['score']}`)\n\n"
                        f"> {src['excerpt']}"
                    )

    st.session_state.messages.append(
        {"role": "assistant", "content": answer, "sources": sources}
    )
