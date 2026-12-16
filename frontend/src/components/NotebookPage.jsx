import { useEffect, useRef, useState } from "react";
import { parseAnswerBlocks, parseInlineTokens } from "../utils/formatAnswer";
import {
  CheckIcon,
  CopyIcon,
  SendIcon,
  WelcomeNotebookSketch,
} from "./Icons";

const STARTER_PROMPTS = [
  { text: "Summarize the uploaded documents", tone: "sticky-yellow" },
  { text: "What are the key takeaways?", tone: "sticky-mint" },
  { text: "List the important dates or numbers", tone: "sticky-sky" },
  { text: "What rules or guidelines are mentioned?", tone: "sticky-peach" },
];

const NO_CONTEXT_PREFIX =
  "I cannot answer this question because the provided documents do not contain";

function getExtensionClass(filename = "") {
  const lower = filename.toLowerCase();
  if (lower.endsWith(".pdf")) return "badge-pdf";
  if (lower.endsWith(".docx")) return "badge-docx";
  if (lower.endsWith(".xlsx") || lower.endsWith(".xls")) return "badge-xlsx";
  return "badge-txt";
}

function getExtensionLabel(filename = "") {
  const parts = filename.split(".");
  return parts.length > 1 ? parts.pop().toUpperCase() : "DOC";
}

function FormattedText({ text }) {
  const tokens = parseInlineTokens(text);
  return (
    <>
      {tokens.map((tok, i) =>
        tok.bold ? (
          <mark key={i} className="ink-highlight">
            {tok.text}
          </mark>
        ) : (
          <span key={i}>{tok.text}</span>
        )
      )}
    </>
  );
}

export default function NotebookPage({
  messages,
  isAsking,
  selectedCitation,
  onSendQuestion,
  onClearChat,
  onSelectCitation,
}) {
  const [input, setInput] = useState("");
  const [copiedIndex, setCopiedIndex] = useState(null);
  const threadEndRef = useRef(null);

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

  const todayLabel = new Date().toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });

  return (
    <main className="notebook-shell">
      <div className="spiral-spine" aria-hidden="true" />
      <div className="margin-line" aria-hidden="true" />

      <header className="notebook-topbar">
        <span className="margin-date">{todayLabel}</span>
        <button
          type="button"
          className="clear-chat-btn"
          onClick={onClearChat}
          disabled={messages.length === 0 && !isAsking}
        >
          Clear Chat
        </button>
      </header>

      <div className="notebook-scroll">
        {messages.length === 0 && !isAsking ? (
          <section className="welcome-stage">
            <div className="welcome-sketch">
              <WelcomeNotebookSketch />
            </div>
            <h2 className="welcome-title">Ask your documents anything</h2>
            <p className="welcome-subtitle">
              Select a prompt below or type your own question.
            </p>
            <div className="starter-grid">
              {STARTER_PROMPTS.map((item) => (
                <button
                  key={item.text}
                  type="button"
                  className={`starter-sticky ${item.tone}`}
                  onClick={() => submit(item.text)}
                >
                  <span className="sticky-tape" aria-hidden="true" />
                  <span>{item.text}</span>
                </button>
              ))}
            </div>
          </section>
        ) : (
          <div className="messages-thread">
            {messages.map((msg, idx) => {
              if (msg.role === "user") {
                return (
                  <div key={idx} className="user-note-row">
                    <div className="user-sticky-note">
                      <span className="sticky-tape" aria-hidden="true" />
                      <p>{msg.content}</p>
                    </div>
                  </div>
                );
              }

              const isRefusal = msg.content.startsWith(NO_CONTEXT_PREFIX);
              const blocks = parseAnswerBlocks(msg.content);
              const sources = msg.sources || [];

              return (
                <article
                  key={idx}
                  className={`assistant-entry ${isRefusal ? "refusal-entry" : ""}`}
                >
                  <div className="entry-trace">
                    {isRefusal
                      ? "Checked binder · No matching document evidence found"
                      : `Checked binder · Cited ${sources.length} passage${sources.length === 1 ? "" : "s"}`}
                  </div>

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
                              className={`citation-tab ${getExtensionClass(src.source)} ${isSelected ? "active" : ""}`}
                              onClick={() => onSelectCitation(src)}
                            >
                              <span className="cit-ext">
                                {getExtensionLabel(src.source)}
                              </span>
                              <span className="cit-name">{src.source}</span>
                              <span className="cit-chunk">#{src.chunk_index}</span>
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
              <div className="assistant-entry loading-entry">
                <div className="entry-trace loading-pulse">
                  Searching binder &amp; synthesizing answer...
                </div>
                <div className="skeleton-line wide" />
                <div className="skeleton-line medium" />
              </div>
            )}

            <div ref={threadEndRef} />
          </div>
        )}
      </div>

      <footer className="composer-wrap">
        <div className="composer-box">
          <textarea
            rows={1}
            className="composer-input"
            placeholder="Ask a question about your documents..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
          />
          <button
            type="button"
            className="send-btn"
            aria-label="Send question"
            disabled={!input.trim() || isAsking}
            onClick={() => submit(input)}
          >
            <SendIcon />
          </button>
        </div>
      </footer>
    </main>
  );
}
