/**
 * Parses inline **bold** segments into an array of { text, bold } tokens.
 */
export function parseInlineTokens(line) {
  const cleaned = line.replace(/(?<!\*)\*([^*]+)\*(?!\*)/g, "$1");
  const tokens = [];
  const regex = /\*\*(.+?)\*\*/g;
  let lastIndex = 0;
  let match;

  while ((match = regex.exec(cleaned)) !== null) {
    if (match.index > lastIndex) {
      tokens.push({ text: cleaned.slice(lastIndex, match.index), bold: false });
    }
    tokens.push({ text: match[1], bold: true });
    lastIndex = regex.lastIndex;
  }

  if (lastIndex < cleaned.length) {
    tokens.push({ text: cleaned.slice(lastIndex), bold: false });
  }
  return tokens;
}

/**
 * Converts an answer string into structured blocks:
 * { type: "title" | "subtitle" | "list" | "ordered_list" | "paragraph", ... }
 */
export function parseAnswerBlocks(answer) {
  if (!answer) return [];
  const lines = answer.split(/\r?\n/);
  const blocks = [];
  let listType = null;
  let listItems = [];

  const flushList = () => {
    if (listItems.length > 0) {
      blocks.push({ type: listType, items: listItems });
      listItems = [];
      listType = null;
    }
  };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line || /^-{3,}$/.test(line)) {
      flushList();
      continue;
    }

    if (line.startsWith("- ") || line.startsWith("• ") || line.startsWith("* ")) {
      if (listType && listType !== "list") flushList();
      listType = "list";
      listItems.push(line.slice(2).trim());
      continue;
    }

    if (/^\d+\.\s+/.test(line)) {
      const text = line.replace(/^\d+\.\s+/, "").trim();
      // Treat standalone numbered bold lines like "1. **Section Title**" as subtitles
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
  return blocks;
}
