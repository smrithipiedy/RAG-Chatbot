const API_BASE = "/api";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options);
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
  return `${API_BASE}/documents/${encodeURIComponent(filename)}/file`;
}

export function askQuestion(question) {
  return request("/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
}
