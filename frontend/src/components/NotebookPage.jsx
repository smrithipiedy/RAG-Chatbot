import { useEffect, useRef, useState } from "react";
import { parseAnswerBlocks, parseInlineTokens } from "../utils/formatAnswer";
import { CheckIcon, CopyIcon, MenuIcon, PaperclipIcon, SendIcon, UploadIcon } from "./Icons";

const STARTER_PROMPTS = [
  "Summarize the uploaded documents",
  "What are the key takeaways?",
  "List the important dates or numbers",
  "What rules or guidelines are mentioned?",
];

const NO_CONTEXT_PREFIX =
  "I cannot answer this question because the provided documents do not contain";

function FormattedText({ text }) {
  const tokens = parseInlineTokens(text);
  return (
    <>
      {tokens.map((tok, i) => {
        if (tok.type === "bold") {
          return <strong key={i}>{tok.text}</strong>;
        }
        if (tok.type === "code") {
          return (
            <code key={i} className="inline-code">
              {tok.text}
            </code>
          );
        }
        if (tok.type === "link") {
          return (
            <a
              key={i}
              className="inline-link"
              href={tok.href}
              target="_blank"
              rel="noopener noreferrer"
            >
              {tok.text}
            </a>
          );
        }
        return <span key={i}>{tok.text}</span>;
      })}
    </>
  );
}

export default function NotebookPage({
  messages,
  isAsking,
  isUploading,
  docCount,
  selectedCitation,
  onOpenSidebar,
  onSendQuestion,
  onUploadFiles,
  onClearChat,
  onSelectCitation,
}) {
  const [input, setInput] = useState("");
  const [copiedIndex, setCopiedIndex] = useState(null);
  const threadEndRef = useRef(null);
  const attachInputRef = useRef(null);

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isAsking]);

  const submit = (text) => {
    const trimmed = text.trim();
    if (!trimmed || isAsking) return;
    setInput("");
    onSendQuestion(trimmed);
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit(input);
    }
  };

  const handleCopy = async (content, idx) => {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedIndex(idx);
      setTimeout(() => setCopiedIndex(null), 1600);
    } catch {
      // Clipboard blocked in non-secure context
    }
  };

  return (
    <main className="chat-main">
      <header className="chat-topbar">
        <button
          type="button"
          className="mobile-menu-btn"
          aria-label="Open Knowledge Base"
          onClick={onOpenSidebar}
        >
          <MenuIcon />
          <span>Docs ({docCount})</span>
        </button>
        <button
          type="button"
          className="new-chat-btn"
          onClick={onClearChat}
          disabled={messages.length === 0 && !isAsking}
        >
          <UploadIcon />
          <span>New Chat</span>
        </button>
      </header>

      <div className="chat-scroll">
        <div className="chat-column">
          {messages.length === 0 && !isAsking ? (
            <section className="welcome-stage">
              <h2 className="welcome-title">How can I help with your documents?</h2>
              <p className="welcome-subtitle">
                Ask a question below or start with one of these prompts.
              </p>
              <div className="starter-grid">
                {STARTER_PROMPTS.map((text) => (
                  <button
                    key={text}
                    type="button"
                    className="starter-pill"
                    onClick={() => submit(text)}
                  >
                    {text}
                  </button>
                ))}
              </div>
            </section>
          ) : (
            <div className="messages-thread">
              {messages.map((msg, idx) => {
                if (msg.role === "user") {
                  return (
                    <div key={idx} className="user-row">
                      <div className="user-bubble">
                        <p>{msg.content}</p>
                      </div>
                    </div>
                  );
                }
                if (!msg.content) return null;

                const isRefusal = msg.content.startsWith(NO_CONTEXT_PREFIX);
                const blocks = parseAnswerBlocks(msg.content);
                const sources = msg.sources || [];

                return (
                  <article key={idx} className="assistant-entry">
                    <div className="entry-body">
                      {blocks.map((block, bIdx) => {
                        if (block.type === "title") {
                          return (
                            <h3 key={bIdx} className="entry-title">
                              {block.text}
                            </h3>
                          );
                        }
                        if (block.type === "subtitle") {
                          return (
                            <h4 key={bIdx} className="entry-subtitle">
                              {block.text}
                            </h4>
                          );
                        }
                        if (block.type === "list") {
                          return (
                            <ul key={bIdx} className="entry-list">
                              {block.items.map((item, iIdx) => (
                                <li key={iIdx}>
                                  <FormattedText text={item} />
                                </li>
                              ))}
                            </ul>
                          );
                        }
                        if (block.type === "ordered_list") {
                          return (
                            <ol key={bIdx} className="entry-ordered-list">
                              {block.items.map((item, iIdx) => (
                                <li key={iIdx}>
                                  <FormattedText text={item} />
                                </li>
                              ))}
                            </ol>
                          );
                        }
                        if (block.type === "table") {
                          return (
                            <div key={bIdx} className="entry-table-wrap">
                              <table className="entry-table">
                                <thead>
                                  <tr>
                                    {block.headers.map((h, hIdx) => (
                                      <th key={hIdx}>
                                        <FormattedText text={h} />
                                      </th>
                                    ))}
                                  </tr>
                                </thead>
                                <tbody>
                                  {block.rows.map((row, rIdx) => (
                                    <tr key={rIdx}>
                                      {row.map((cell, cIdx) => (
                                        <td key={cIdx}>
                                          <FormattedText text={cell} />
                                        </td>
                                      ))}
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          );
                        }
                        return (
                          <p key={bIdx} className="entry-paragraph">
                            <FormattedText text={block.text} />
                          </p>
                        );
                      })}
                    </div>

                    {!isRefusal && (
                      <div className="entry-footer">
                        <div className="citation-row">
                          {sources.map((src, sIdx) => {
                            const isSelected =
                              selectedCitation &&
                              selectedCitation.source === src.source &&
                              selectedCitation.chunk_index === src.chunk_index &&
                              selectedCitation.excerpt === src.excerpt;
                            return (
                              <button
                                key={`${src.source}-${src.chunk_index}-${sIdx}`}
                                type="button"
                                className={`citation-chip ${isSelected ? "active" : ""}`}
                                onClick={() => onSelectCitation(src)}
                              >
                                <span>{src.source}</span>
                                <span className="cit-chunk">
                                  · Chunk {src.chunk_index}
                                </span>
                              </button>
                            );
                          })}
                        </div>

                        <button
                          type="button"
                          className="copy-btn"
                          onClick={() => handleCopy(msg.content, idx)}
                        >
                          {copiedIndex === idx ? <CheckIcon /> : <CopyIcon />}
                          <span>{copiedIndex === idx ? "Copied" : "Copy"}</span>
                        </button>
                      </div>
                    )}
                  </article>
                );
              })}

              {isAsking && (
                <div className="assistant-entry">
                  <div className="loading-label">Searching documents...</div>
                  <div className="skeleton-line wide" />
                  <div className="skeleton-line medium" />
                </div>
              )}

              <div ref={threadEndRef} />
            </div>
          )}
        </div>
      </div>

      <footer className="composer-wrap">
        <div className="composer-box">
          <textarea
            rows={1}
            className="composer-input"
            placeholder="Message RAGVerse..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
          />
          <div className="composer-actions">
            <input
              ref={attachInputRef}
              type="file"
              multiple
              accept=".pdf,.docx,.txt,.xlsx,.xls"
              className="sr-only"
              onChange={(e) => {
                if (e.target.files?.length) onUploadFiles(e.target.files);
                e.target.value = "";
              }}
            />
            <button
              type="button"
              className="attach-btn"
              title="Attach documents"
              aria-label="Attach documents"
              disabled={isUploading}
              onClick={() => attachInputRef.current?.click()}
            >
              <PaperclipIcon />
            </button>
            <button
              type="button"
              className="send-btn"
              aria-label="Send message"
              disabled={!input.trim() || isAsking}
              onClick={() => submit(input)}
            >
              <SendIcon />
            </button>
          </div>
        </div>
      </footer>
    </main>
  );
}
