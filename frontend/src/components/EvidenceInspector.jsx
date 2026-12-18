import { useState } from "react";
import { getDocumentUrl } from "../api/ragClient";
import { CheckIcon, CloseIcon, CopyIcon, ExternalLinkIcon } from "./Icons";

function getFileLabel(filename = "") {
  const parts = filename.split(".");
  return parts.length > 1 ? parts.pop().toUpperCase() : "DOC";
}

export default function EvidenceInspector({ citation, onClose }) {
  const [copied, setCopied] = useState(false);
  if (!citation) return null;

  const matchPercent = Math.min(
    100,
    Math.max(0, Math.round((citation.score || 0) * 100))
  );

  const handleCopyExcerpt = async () => {
    try {
      await navigator.clipboard.writeText(citation.excerpt || "");
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // Ignore clipboard permission errors
    }
  };

  return (
    <aside className="inspector-panel">
      <div className="inspector-header">
        <div>
          <h2 className="inspector-title">Source Evidence</h2>
          <p className="inspector-subtitle">Retrieved passage verification</p>
        </div>
        <button
          type="button"
          className="inspector-close"
          aria-label="Close source evidence"
          onClick={onClose}
        >
          <CloseIcon />
        </button>
      </div>

      <div className="evidence-meta-card">
        <div className="evidence-file-row">
          <span className="evidence-type-pill">{getFileLabel(citation.source)}</span>
          <span className="chunk-pill">Chunk #{citation.chunk_index}</span>
        </div>

        <a
          className="inspector-source-link"
          href={getDocumentUrl(citation.source)}
          target="_blank"
          rel="noopener noreferrer"
          title={`Open ${citation.source}`}
        >
          <span>{citation.source}</span>
          <ExternalLinkIcon />
        </a>

        <div className="match-header">
          <span className="match-caption">Relevance</span>
          <span className="match-label">{matchPercent}% Match</span>
        </div>
        <div className="match-bar-track">
          <div
            className="match-bar-fill"
            style={{ width: `${matchPercent}%` }}
          />
        </div>

        <a
          className="inspector-open-btn"
          href={getDocumentUrl(citation.source)}
          target="_blank"
          rel="noopener noreferrer"
        >
          <span>Open source document</span>
          <ExternalLinkIcon />
        </a>
      </div>

      <div className="quote-card">
        <div className="quote-header">
          <span className="quote-label">Matched Excerpt</span>
          <button type="button" className="quote-copy-btn" onClick={handleCopyExcerpt}>
            {copied ? <CheckIcon /> : <CopyIcon />}
            <span>{copied ? "Copied" : "Copy"}</span>
          </button>
        </div>
        <p className="quote-text">&ldquo;{citation.excerpt}&rdquo;</p>
      </div>
    </aside>
  );
}
