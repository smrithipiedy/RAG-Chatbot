/**
 * Parses inline Markdown links [label](url), bare URLs, **bold**, and `code`
 * into structured tokens for safe React rendering.
 */
export function parseInlineTokens(line) {
  const cleaned = line.replace(/(?<!\*)\*([^*]+)\*(?!\*)/g, "$1");
  const tokens = [];
  const pattern =
    /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|(https?:\/\/[^\s<>()]+)|\*\*(.+?)\*\*|`([^`]+)`/g;
  let lastIndex = 0;
  let match;

  while ((match = pattern.exec(cleaned)) !== null) {
    if (match.index > lastIndex) {
      tokens.push({ type: "text", text: cleaned.slice(lastIndex, match.index) });
    }

    if (match[1] && match[2]) {
      tokens.push({ type: "link", text: match[1], href: match[2] });
    } else if (match[3]) {
      const url = match[3].replace(/[.,;:!?)]+$/, "");
      const trailing = match[3].slice(url.length);
      tokens.push({ type: "link", text: url, href: url });
      if (trailing) tokens.push({ type: "text", text: trailing });
    } else if (match[4]) {
      tokens.push({ type: "bold", text: match[4] });
    } else if (match[5]) {
      tokens.push({ type: "code", text: match[5] });
    }

    lastIndex = pattern.lastIndex;
  }

  if (lastIndex < cleaned.length) {
    tokens.push({ type: "text", text: cleaned.slice(lastIndex) });
  }
  return tokens;
}

/**
 * Converts an answer string into structured blocks:
 * { type: "title" | "subtitle" | "list" | "ordered_list" | "table" | "paragraph", ... }
 */
export function parseAnswerBlocks(answer) {
  if (!answer) return [];
  const lines = answer.split(/\r?\n/);
  const blocks = [];
  let listType = null;
  let listItems = [];
  let tableRows = [];

  const flushList = () => {
    if (listItems.length > 0) {
      blocks.push({ type: listType, items: listItems });
      listItems = [];
      listType = null;
    }
  };

  const flushTable = () => {
    if (tableRows.length === 0) return;
    const splitRow = (row) =>
      row
        .replace(/^\|/, "")
        .replace(/\|$/, "")
        .split("|")
        .map((c) => c.trim());
    const headers = splitRow(tableRows[0]);
    const bodyRows = tableRows
      .slice(1)
      .filter((r) => !/^\|?[\s:-]+\|[\s|:-]*$/.test(r))
      .map(splitRow);
    blocks.push({ type: "table", headers, rows: bodyRows });
    tableRows = [];
  };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line || /^-{3,}$/.test(line)) {
      flushList();
      flushTable();
      continue;
    }

    if (line.startsWith("|") && line.endsWith("|")) {
      flushList();
      tableRows.push(line);
      continue;
    }
    flushTable();

    if (line.startsWith("- ") || line.startsWith("• ") || line.startsWith("* ")) {
      const itemText = line.slice(2).trim();
      if (/^\*\*[^*]+\*\*:?$/.test(itemText)) {
        flushList();
        blocks.push({ type: "subtitle", text: itemText.replace(/^\*\*|\*\*:?$/g, "").trim() });
        continue;
      }
      if (listType && listType !== "list") flushList();
      listType = "list";
      listItems.push(itemText);
      continue;
    }

    if (/^\d+\.\s+/.test(line)) {
      const text = line.replace(/^\d+\.\s+/, "").trim();
      if (/^\*\*[^*]+\*\*$/.test(text)) {
        flushList();
        blocks.push({ type: "subtitle", text: text.slice(2, -2) });
        continue;
      }
      if (listType && listType !== "ordered_list") flushList();
      listType = "ordered_list";
      listItems.push(text);
      continue;
    }

    flushList();

    if (line.startsWith("### ")) {
      blocks.push({ type: "subtitle", text: line.slice(4).trim() });
    } else if (line.startsWith("## ") || line.startsWith("# ")) {
      blocks.push({ type: "title", text: line.replace(/^#{1,2}\s+/, "").trim() });
    } else if (/^\*\*[^*]+\*\*$/.test(line)) {
      blocks.push({ type: "subtitle", text: line.slice(2, -2).trim() });
    } else {
      blocks.push({ type: "paragraph", text: line });
    }
  }

  flushList();
  flushTable();
  return blocks;
}
