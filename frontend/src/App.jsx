import { useCallback, useEffect, useState } from "react";
import {
  askQuestionStream,
  deleteDocumentsBatch,
  fetchDocuments,
  triggerReindex,
  uploadDocuments,
} from "./api/ragClient";
import DocumentBinder from "./components/DocumentBinder";
import EvidenceInspector from "./components/EvidenceInspector";
import NotebookPage from "./components/NotebookPage";

export default function App() {
  const [isOnline, setIsOnline] = useState(false);
  const [documents, setDocuments] = useState([]);
  const [isIndexingBg, setIsIndexingBg] = useState(false);
  const [messages, setMessages] = useState([]);
  const [selectedCitation, setSelectedCitation] = useState(null);
  const [isAsking, setIsAsking] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isReindexing, setIsReindexing] = useState(false);
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const [toast, setToast] = useState(null);

  const showToast = useCallback((text, type = "info") => {
    setToast({ text, type });
    setTimeout(() => {
      setToast((prev) => (prev?.text === text ? null : prev));
    }, 3400);
  }, []);

  const refreshData = useCallback(async () => {
    try {
      const docsRes = await fetchDocuments();
      setIsOnline(true);
      setDocuments(docsRes.documents || []);
      setIsIndexingBg(Boolean(docsRes.is_indexing));
    } catch {
      setIsOnline(false);
    }
  }, []);

  useEffect(() => {
    refreshData();
    const timer = setInterval(refreshData, isIndexingBg ? 1500 : 15000);
    return () => clearInterval(timer);
  }, [refreshData, isIndexingBg]);

  const handleUploadFiles = async (fileList) => {
    setIsUploading(true);
    try {
      const res = await uploadDocuments(fileList);
      setDocuments(res.documents || []);
      setIsIndexingBg(false);
      showToast(`Indexed ${res.uploaded.length} file(s).`, "success");
    } catch (err) {
      await refreshData();
      showToast(err.message || "Failed to upload files.", "error");
    } finally {
      setIsUploading(false);
    }
  };

  const handleDeleteDocumentsBatch = async (filenames) => {
    if (!filenames.length) return;
    const previousDocs = documents;
    const targetSet = new Set(filenames);

    setDocuments((prev) => prev.filter((doc) => !targetSet.has(doc.filename)));
    if (selectedCitation && targetSet.has(selectedCitation.source)) {
      setSelectedCitation(null);
    }

    try {
      await deleteDocumentsBatch(filenames);
      showToast(`Removed ${filenames.length} document(s).`, "info");
    } catch (err) {
      setDocuments(previousDocs);
      showToast(err.message || "Failed to delete documents.", "error");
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
    setMessages((prev) => [
      ...prev,
      { role: "user", content: question },
      { role: "assistant", content: "", sources: [] },
    ]);
    setIsAsking(true);

    try {
      await askQuestionStream(question, {
        onToken: (token) => {
          setIsAsking(false);
          setMessages((prev) => {
            const next = [...prev];
            const last = next[next.length - 1];
            if (last?.role === "assistant") {
              next[next.length - 1] = { ...last, content: last.content + token };
            }
            return next;
          });
        },
        onDone: (evt) => {
          setMessages((prev) => {
            const next = [...prev];
            const last = next[next.length - 1];
            if (last?.role === "assistant") {
              next[next.length - 1] = {
                ...last,
                content: evt.answer,
                sources: evt.sources || [],
              };
            }
            return next;
          });
        },
      });
    } catch (err) {
      setMessages((prev) => {
        const next = [...prev];
        const last = next[next.length - 1];
        if (last?.role === "assistant") {
          const isNetworkError = err instanceof TypeError;
          next[next.length - 1] = {
            ...last,
            content: isNetworkError
              ? "Could not reach the server. Please check your connection and try again."
              : err.message,
            sources: [],
          };
        }
        return next;
      });
    } finally {
      setIsAsking(false);
    }
  };

  const handleClearChat = () => {
    setMessages([]);
    setSelectedCitation(null);
  };

  return (
    <>
      {toast && (
        <div className={`toast-note toast-${toast.type}`} role="status">
          {toast.text}
        </div>
      )}

      <div
        className={`workspace-shell ${selectedCitation ? "with-inspector" : ""} ${
          isSidebarCollapsed ? "sidebar-collapsed" : ""
        }`}
      >
        {(isSidebarOpen || selectedCitation) && (
          <div
            className="mobile-backdrop"
            onClick={() => {
              setIsSidebarOpen(false);
              setSelectedCitation(null);
            }}
          />
        )}

        <DocumentBinder
          isOnline={isOnline}
          documents={documents}
          isUploading={isUploading}
          isReindexing={isReindexing}
          isMobileOpen={isSidebarOpen}
          onCloseMobile={() => setIsSidebarOpen(false)}
          onUploadFiles={handleUploadFiles}
          onDeleteDocumentsBatch={handleDeleteDocumentsBatch}
          onReindex={handleReindex}
        />

        <NotebookPage
          messages={messages}
          isAsking={isAsking}
          isUploading={isUploading}
          isOnline={isOnline}
          docCount={documents.length}
          selectedCitation={selectedCitation}
          isSidebarCollapsed={isSidebarCollapsed}
          onToggleSidebar={() => setIsSidebarCollapsed((prev) => !prev)}
          onOpenSidebar={() => setIsSidebarOpen(true)}
          onSendQuestion={handleSendQuestion}
          onUploadFiles={handleUploadFiles}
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
    </>
  );
}
