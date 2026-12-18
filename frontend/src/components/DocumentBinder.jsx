import { useRef, useState } from "react";
import { getDocumentUrl } from "../api/ragClient";
import {
  CloseIcon,
  ExternalLinkIcon,
  NotebookLogoIcon,
  RefreshIcon,
  SearchIcon,
  TrashIcon,
  UploadIcon,
} from "./Icons";

const FILE_LABELS = {
  ".pdf": "PDF",
  ".docx": "DOCX",
  ".txt": "TXT",
  ".xlsx": "XLSX",
  ".xls": "XLS",
};

export default function DocumentBinder({
  isOnline,
  documents,
  isUploading,
  isReindexing,
  isMobileOpen,
  onCloseMobile,
  onUploadFiles,
  onDeleteDocumentsBatch,
  onReindex,
}) {
  const [isDragging, setIsDragging] = useState(false);
  const [selectedFiles, setSelectedFiles] = useState([]);
  const [filterText, setFilterText] = useState("");
  const fileInputRef = useRef(null);

  const query = filterText.trim().toLowerCase();
  const filteredDocs = query
    ? documents.filter((d) => d.filename.toLowerCase().includes(query))
    : documents;

  const visibleSelected = selectedFiles.filter((name) =>
    documents.some((d) => d.filename === name)
  );
  const allSelected =
    documents.length > 0 && visibleSelected.length === documents.length;

  const toggleSelect = (filename) => {
    setSelectedFiles((prev) =>
      prev.includes(filename)
        ? prev.filter((item) => item !== filename)
        : [...prev, filename]
    );
  };

  const toggleSelectAll = () => {
    setSelectedFiles(allSelected ? [] : documents.map((d) => d.filename));
  };

  const handleBulkDelete = () => {
    if (visibleSelected.length === 0) return;
    onDeleteDocumentsBatch(visibleSelected);
    setSelectedFiles([]);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files?.length) {
      onUploadFiles(e.dataTransfer.files);
    }
  };

  return (
    <aside className={`sidebar-panel ${isMobileOpen ? "mobile-open" : ""}`}>
      <div className="sidebar-header">
        <div className="brand-row">
          <span className="brand-icon">
            <NotebookLogoIcon />
          </span>
          <div className="brand-info">
            <h1 className="brand-title">RAGVerse</h1>
            <div className="status-line">
              <span className={`status-dot ${isOnline ? "online" : "offline"}`} />
              <span>{isOnline ? "Connected" : "Backend Offline"}</span>
            </div>
          </div>
          <button
            type="button"
            className="mobile-close-btn"
            aria-label="Close sidebar"
            onClick={onCloseMobile}
          >
            <CloseIcon />
          </button>
        </div>
      </div>

      <div className="sidebar-content">
        <div
          className={`upload-zone ${isDragging ? "dragging" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
        >
          <input
            ref={fileInputRef}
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
            className="upload-btn"
            disabled={isUploading}
            onClick={() => fileInputRef.current?.click()}
          >
            <UploadIcon />
            <span>{isUploading ? "Uploading..." : "Upload documents"}</span>
          </button>
          <div className="format-hint">PDF · DOCX · TXT · XLSX</div>
        </div>

        <div className="section-row">
          <span className="section-label">
            Knowledge Base ({documents.length})
          </span>
          {documents.length > 1 && (
            <button
              type="button"
              className="select-all-btn"
              onClick={toggleSelectAll}
            >
              {allSelected ? "Unselect all" : "Select all"}
            </button>
          )}
        </div>

        {documents.length > 2 && (
          <div className="sidebar-search">
            <SearchIcon />
            <input
              type="search"
              className="sidebar-search-input"
              placeholder="Filter documents..."
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
            />
          </div>
        )}

        {visibleSelected.length > 0 && (
          <div className="bulk-action-bar">
            <span>{visibleSelected.length} selected</span>
            <button
              type="button"
              className="bulk-delete-btn"
              onClick={handleBulkDelete}
            >
              <TrashIcon />
              <span>Delete ({visibleSelected.length})</span>
            </button>
          </div>
        )}

        <div className="doc-list">
          {documents.length === 0 ? (
            <div className="empty-vault-note">
              No documents indexed yet. Upload PDF, DOCX, TXT, or Excel files above.
            </div>
          ) : filteredDocs.length === 0 ? (
            <div className="empty-vault-note">
              No documents match &ldquo;{filterText}&rdquo;.
            </div>
          ) : (
            filteredDocs.map((doc) => {
              const label = FILE_LABELS[doc.file_type] || "FILE";
              const typeClass = `type-${label.toLowerCase()}`;
              const isChecked = visibleSelected.includes(doc.filename);
              return (
                <div
                  key={doc.filename}
                  className={`doc-card ${isChecked ? "selected" : ""}`}
                >
                  <input
                    type="checkbox"
                    className="doc-checkbox"
                    checked={isChecked}
                    aria-label={`Select ${doc.filename}`}
                    onChange={() => toggleSelect(doc.filename)}
                  />
                  <div className="doc-card-body">
                    <div className="doc-top-meta">
                      <span className={`doc-type-tag ${typeClass}`}>{label}</span>
                      <span className="doc-chunks">
                        {doc.chunk_count === 0
                          ? "Indexing..."
                          : `${doc.chunk_count} ${doc.chunk_count === 1 ? "chunk" : "chunks"}`}
                      </span>
                    </div>
                    <a
                      className="doc-name-link"
                      href={getDocumentUrl(doc.filename)}
                      target="_blank"
                      rel="noopener noreferrer"
                      title={`Open ${doc.filename}`}
                    >
                      <span className="doc-name">{doc.filename}</span>
                      <ExternalLinkIcon />
                    </a>
                  </div>
                </div>
              );
            })
          )}
        </div>

        <button
          type="button"
          className="reindex-btn"
          disabled={isReindexing}
          onClick={onReindex}
        >
          <RefreshIcon spinning={isReindexing} />
          <span>{isReindexing ? "Re-indexing..." : "Re-index"}</span>
        </button>
      </div>
    </aside>
  );
}
