import { useRef, useState } from "react";
import { NotebookLogoIcon, RefreshIcon, TrashIcon, UploadIcon } from "./Icons";

const FILE_TYPE_META = {
  ".pdf": { label: "PDF", className: "badge-pdf" },
  ".docx": { label: "DOCX", className: "badge-docx" },
  ".txt": { label: "TXT", className: "badge-txt" },
  ".xlsx": { label: "XLSX", className: "badge-xlsx" },
  ".xls": { label: "XLS", className: "badge-xlsx" },
};

export default function DocumentBinder({
  isOnline,
  documents,
  isUploading,
  isReindexing,
  deletingFile,
  onUploadFiles,
  onDeleteDocument,
  onReindex,
}) {
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef(null);

  const handleFiles = (fileList) => {
    if (!fileList || fileList.length === 0) return;
    onUploadFiles(fileList);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    handleFiles(e.dataTransfer.files);
  };

  return (
    <aside className="binder-panel">
      <div className="binder-header">
        <div className="brand-row">
          <span className="brand-icon">
            <NotebookLogoIcon />
          </span>
          <div>
            <h1 className="brand-title">RAG Chatbot</h1>
            <div className="status-line">
              <span className={`status-dot ${isOnline ? "online" : "offline"}`} />
              <span>{isOnline ? "Connected" : "Backend Offline"}</span>
            </div>
          </div>
        </div>
      </div>

      <div className="binder-content">
        <div
          className={`upload-zone ${isDragging ? "dragging" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
        >
          <span className="washi-tape upload-tape" aria-hidden="true" />
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.docx,.txt,.xlsx,.xls"
            className="sr-only"
            onChange={(e) => {
              handleFiles(e.target.files);
              e.target.value = "";
            }}
          />
          <div className="upload-title">Import Documents</div>
          <button
            type="button"
            className="upload-btn"
            disabled={isUploading}
            onClick={() => fileInputRef.current?.click()}
          >
            <UploadIcon />
            <span>{isUploading ? "Uploading..." : "Upload Files"}</span>
          </button>
          <div className="format-pills">
            <span className="format-pill badge-pdf">PDF</span>
            <span className="format-pill badge-docx">DOCX</span>
            <span className="format-pill badge-txt">TXT</span>
            <span className="format-pill badge-xlsx">XLSX</span>
          </div>
        </div>

        <div className="section-label">
          Indexed Documents ({documents.length})
        </div>

        <div className="doc-list">
          {documents.length === 0 ? (
            <div className="empty-binder-note">
              No documents indexed yet. Upload PDF, DOCX, TXT, or Excel files above.
            </div>
          ) : (
            documents.map((doc) => {
              const meta = FILE_TYPE_META[doc.file_type] || {
                label: "FILE",
                className: "badge-txt",
              };
              const isDeleting = deletingFile === doc.filename;
              return (
                <div key={doc.filename} className={`doc-card ${meta.className}`}>
                  <div className="doc-card-accent" />
                  <div className="doc-card-body">
                    <div className="doc-name" title={doc.filename}>
                      {doc.filename}
                    </div>
                    <div className="doc-meta">
                      <span className={`doc-type-tag ${meta.className}`}>
                        {meta.label}
                      </span>
                      <span>{doc.chunk_count} chunks</span>
                    </div>
                  </div>
                  <button
                    type="button"
                    className="doc-delete-btn"
                    title={`Delete ${doc.filename}`}
                    aria-label={`Delete ${doc.filename}`}
                    disabled={isDeleting}
                    onClick={() => onDeleteDocument(doc.filename)}
                  >
                    <TrashIcon />
                  </button>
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
