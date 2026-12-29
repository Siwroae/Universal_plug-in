function escapeXml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function jsonToXml(value: unknown, nodeName = "root"): string {
  if (value === null || value === undefined) return `<${nodeName}/>`;
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return `<${nodeName}>${escapeXml(String(value))}</${nodeName}>`;
  }
  if (Array.isArray(value)) {
    return value.map((item) => jsonToXml(item, nodeName.replace(/s$/, "") || "item")).join("");
  }
  if (typeof value === "object") {
    const body = Object.entries(value as Record<string, unknown>)
      .map(([k, v]) => jsonToXml(v, k))
      .join("");
    return `<${nodeName}>${body}</${nodeName}>`;
  }
  return `<${nodeName}/>`;
}

function nodeToJson(node: Element): unknown {
  const children = Array.from(node.children);
  if (!children.length) {
    const text = node.textContent?.trim() ?? "";
    if (text === "") return "";
    if (text === "true") return true;
    if (text === "false") return false;
    if (text === "null") return null;
    if (/^-?\d+(\.\d+)?$/.test(text)) return Number(text);
    return text;
  }
  const grouped: Record<string, unknown[]> = {};
  for (const child of children) {
    const name = child.tagName;
    grouped[name] ??= [];
    grouped[name].push(nodeToJson(child));
  }
  const result: Record<string, unknown> = {};
  for (const [key, list] of Object.entries(grouped)) {
    result[key] = list.length === 1 ? list[0] : list;
  }
  return result;
}

export function xmlToJson(xml: string): unknown {
  const doc = new DOMParser().parseFromString(xml, "application/xml");
  const err = doc.querySelector("parsererror");
  if (err) throw new Error(err.textContent || "XML 解析失败");
  const root = doc.documentElement;
  return { [root.tagName]: nodeToJson(root) };
}

export function jsonTextToXml(jsonText: string): string {
  const value = JSON.parse(jsonText);
  const xml = jsonToXml(value, "root");
  return `<?xml version="1.0" encoding="UTF-8"?>\n${prettyXml(xml)}`;
}

export function prettyXml(xml: string): string {
  const compact = xml.replace(/>\s+</g, "><").trim();
  let indent = 0;
  return compact.replace(/<(\/)?([^/> ]+)[^>]*>/g, (match, close, _name, offset) => {
    const selfClose = match.endsWith("/>") || /^<\?/.test(match);
    const pad = "  ".repeat(close ? Math.max(indent - 1, 0) : indent);
    if (close) indent = Math.max(indent - 1, 0);
    else if (!selfClose) indent += 1;
    const next = compact[offset + match.length];
    const nl = next ? "\n" : "";
    return `${offset === 0 ? "" : ""}${pad}${match}${nl}`;
  }).replace(/\n+/g, "\n").trim();
}

export function minifyXml(xml: string): string {
  return xml.replace(/>\s+</g, "><").trim();
}
