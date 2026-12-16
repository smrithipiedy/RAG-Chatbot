import { CloseIcon, PaperclipIcon, PushpinIcon } from "./Icons";

export default function EvidenceInspector({ citation, onClose }) {
  if (!citation) return null;

  const matchPercent = Math.min(100, Math.max(0, Math.round((citation.score || 0) * 100)));

  return (
    <aside className="inspector-panel">
      <div className="index-card">
        <div className="pushpin-pin" aria-hidden="true">
          <PushpinIcon />
        </div>
        <div className="paperclip-pin" aria-hidden="true">
          <PaperclipIcon />
        </div>

        <div className="inspector-header">
          <h2 className="inspector-title">Evidence Inspector</h2>
          <button
            type="button"
            className="inspector-close"
            aria-label="Close inspector"
            onClick={onClose}
          >
            <CloseIcon />
          </button>
        </div>

        <div className="inspector-rule" />

        <div className="inspector-meta-row">
          <div>
            <div className="inspector-label">Source Evidence</div>
            <div className="inspector-source">{citation.source}</div>
            <div className="inspector-chunk">Chunk #{citation.chunk_index}</div>
          </div>
          <div className="match-stamp">
            <span className="match-pct">{matchPercent}%</span>
            <span className="match-word">Match</span>
          </div>
        </div>

        <div className="quote-card">
          <p className="quote-text">&ldquo;{citation.excerpt}&rdquo;</p>
        </div>
      </div>
    </aside>
  );
}
