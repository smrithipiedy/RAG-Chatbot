const API_BASE = (import.meta.env.VITE_API_BASE || "/api").replace(/\/$/, "");
const SESSION_STORAGE_KEY = "ragverse_session_id";

function getSessionId() {
  let id = localStorage.getItem(SESSION_STORAGE_KEY);
  if (!id) {
    id =
      typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : `sess_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
    localStorage.setItem(SESSION_STORAGE_KEY, id);
  }
  return id;
}

async function request(path, options = {}) {
  const headers = {
    "X-Session-Id": getSessionId(),
    ...(options.headers || {}),
  };
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await res.json()
    : await res.text();

  if (!res.ok) {
    const message =
      typeof data === "object" && data !== null && data.detail
        ? data.detail
        : `Request failed (${res.status})`;
    throw new Error(message);
  }
  return data;
}

export function fetchHealth() {
  return request("/health");
}

export function fetchDocuments() {
  return request("/documents");
}

export function triggerReindex() {
  return request("/ingest", { method: "POST" });
}

export function uploadDocuments(fileList) {
  const formData = new FormData();
  Array.from(fileList).forEach((file) => {
    formData.append("files", file);
  });
  return request("/upload", {
    method: "POST",
    body: formData,
  });
}

export function deleteDocumentsBatch(filenames) {
  return request("/documents/delete-batch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ filenames }),
  });
}

export function getDocumentUrl(filename) {
  const sid = encodeURIComponent(getSessionId());
  return `${API_BASE}/documents/${encodeURIComponent(filename)}/file?session_id=${sid}`;
}

export async function askQuestionStream(question, { onToken, onDone }) {
  const res = await fetch(`${API_BASE}/ask/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Session-Id": getSessionId(),
    },
    body: JSON.stringify({ question }),
  });
  if (!res.ok || !res.body) {
    throw new Error(`Request failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const lines = buffer.split("\n\n");
    buffer = lines.pop() || "";

    for (const block of lines) {
      const dataLine = block
        .split("\n")
        .find((l) => l.startsWith("data: "));
      if (!dataLine) continue;
      const evt = JSON.parse(dataLine.slice(6));
      if (evt.type === "token") {
        onToken?.(evt.text);
      } else if (evt.type === "done") {
        onDone?.(evt);
      } else if (evt.type === "error") {
        throw new Error(evt.detail || "Streaming error");
      }
    }
  }
}
