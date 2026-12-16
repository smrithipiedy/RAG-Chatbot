import { useCallback, useEffect, useState } from "react";
import {
  askQuestion,
  deleteDocument,
  fetchDocuments,
  fetchHealth,
  triggerReindex,
  uploadDocuments,
} from "./api/ragClient";
import DocumentBinder from "./components/DocumentBinder";
import EvidenceInspector from "./components/EvidenceInspector";
import NotebookPage from "./components/NotebookPage";

export default function App() {
  const [isOnline, setIsOnline] = useState(false);
  const [documents, setDocuments] = useState([]);
  const [messages, setMessages] = useState([]);
  const [selectedCitation, setSelectedCitation] = useState(null);
  const [isAsking, setIsAsking] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isReindexing, setIsReindexing] = useState(false);
  const [deletingFile, setDeletingFile] = useState(null);
  const [toast, setToast] = useState(null);

  const showToast = useCallback((text, type = "info") => {
    setToast({ text, type });
    setTimeout(() => {
      setToast((prev) => (prev?.text === text ? null : prev));
    }, 3400);
  }, []);

  const refreshData = useCallback(async () => {
    try {
      await fetchHealth();
      setIsOnline(true);
      const docsRes = await fetchDocuments();
      setDocuments(docsRes.documents || []);
    } catch {
      setIsOnline(false);
    }
  }, []);

  useEffect(() => {
    refreshData();
    const timer = setInterval(refreshData, 15000);
    return () => clearInterval(timer);
  }, [refreshData]);

  const handleUploadFiles = async (fileList) => {
    setIsUploading(true);
    try {
      const res = await uploadDocuments(fileList);
      await refreshData();
      showToast(
        `Added ${res.uploaded.length} file(s) · ${res.chunks_created} chunks indexed.`,
        "success"
      );
    } catch (err) {
      showToast(err.message || "Failed to upload files.", "error");
    } finally {
      setIsUploading(false);
    }
  };

  const handleDeleteDocument = async (filename) => {
    const previousDocs = documents;
    setDeletingFile(filename);
    // Optimistically remove immediately from the UI
    setDocuments((prev) => prev.filter((doc) => doc.filename !== filename));
    if (selectedCitation?.source === filename) {
      setSelectedCitation(null);
    }

    try {
      await deleteDocument(filename);
      showToast(`Removed "${filename}".`, "info");
    } catch (err) {
      setDocuments(previousDocs);
      showToast(err.message || "Failed to delete document.", "error");
    } finally {
      setDeletingFile(null);
    }
  };

  const handleReindex = async () => {
    setIsReindexing(true);
    try {
      const res = await triggerReindex();
      await refreshData();
      showToast(
        `Indexed ${res.documents_indexed} document(s) into ${res.chunks_created} chunk(s).`,
        "success"
      );
    } catch (err) {
      showToast(err.message || "Re-indexing failed.", "error");
    } finally {
      setIsReindexing(false);
    }
  };

  const handleSendQuestion = async (question) => {
    setMessages((prev) => [...prev, { role: "user", content: question }]);
    setIsAsking(true);

    try {
      const res = await askQuestion(question);
      const sources = res.sources || [];
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: res.answer, sources },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `Could not reach the backend: ${err.message}`,
          sources: [],
        },
      ]);
    } finally {
      setIsAsking(false);
    }
  };

  const handleClearChat = () => {
    setMessages([]);
    setSelectedCitation(null);
  };

  return (
    <div className="desk-surface">
      {toast && (
        <div className={`toast-note toast-${toast.type}`} role="status">
          {toast.text}
        </div>
      )}

      <div className={`notebook-frame ${selectedCitation ? "with-inspector" : ""}`}>
        <div className="page-flags" aria-hidden="true">
          <span className="page-flag flag-rose" />
          <span className="page-flag flag-gold" />
          <span className="page-flag flag-sky" />
          <span className="page-flag flag-mint" />
        </div>
        <DocumentBinder
          isOnline={isOnline}
          documents={documents}
          isUploading={isUploading}
          isReindexing={isReindexing}
          deletingFile={deletingFile}
          onUploadFiles={handleUploadFiles}
          onDeleteDocument={handleDeleteDocument}
          onReindex={handleReindex}
        />

        <NotebookPage
          messages={messages}
          isAsking={isAsking}
          selectedCitation={selectedCitation}
          onSendQuestion={handleSendQuestion}
          onClearChat={handleClearChat}
          onSelectCitation={(src) =>
            setSelectedCitation((prev) =>
              prev &&
              prev.source === src.source &&
              prev.chunk_index === src.chunk_index &&
              prev.excerpt === src.excerpt
                ? null
                : src
            )
          }
        />

        {selectedCitation && (
          <EvidenceInspector
            citation={selectedCitation}
            onClose={() => setSelectedCitation(null)}
          />
        )}
      </div>
    </div>
  );
}
