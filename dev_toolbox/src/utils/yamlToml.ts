/** 极简 TOML：支持顶层键值、一层 [section]、字符串/数字/布尔/简易数组 */

function quoteStr(s: string): string {
  return JSON.stringify(s);
}

function formatValue(v: unknown): string {
  if (v === null || v === undefined) return '""';
  if (typeof v === "string") return quoteStr(v);
  if (typeof v === "number" || typeof v === "boolean") return String(v);
  if (Array.isArray(v)) return `[${v.map(formatValue).join(", ")}]`;
  return quoteStr(JSON.stringify(v));
}

export function jsonToToml(value: unknown): string {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("TOML 根节点需为对象");
  }
  const obj = value as Record<string, unknown>;
  const lines: string[] = [];
  const sections: [string, Record<string, unknown>][] = [];
  for (const [k, v] of Object.entries(obj)) {
    if (v && typeof v === "object" && !Array.isArray(v)) {
      sections.push([k, v as Record<string, unknown>]);
    } else {
      lines.push(`${k} = ${formatValue(v)}`);
    }
  }
  for (const [name, sec] of sections) {
    if (lines.length) lines.push("");
    lines.push(`[${name}]`);
    for (const [k, v] of Object.entries(sec)) {
      if (v && typeof v === "object" && !Array.isArray(v)) {
        lines.push(`${k} = ${quoteStr(JSON.stringify(v))}`);
      } else {
        lines.push(`${k} = ${formatValue(v)}`);
      }
    }
  }
  return lines.join("\n");
}

function parseScalar(raw: string): unknown {
  const s = raw.trim();
  if (s === "true") return true;
  if (s === "false") return false;
  if (/^-?\d+(\.\d+)?$/.test(s)) return Number(s);
  if (s.startsWith("[") && s.endsWith("]")) {
    const inner = s.slice(1, -1).trim();
    if (!inner) return [];
    return inner.split(",").map((x) => parseScalar(x));
  }
  if ((s.startsWith('"') && s.endsWith('"')) || (s.startsWith("'") && s.endsWith("'"))) {
    try {
      return JSON.parse(s.replace(/^'/, '"').replace(/'$/, '"'));
    } catch {
      return s.slice(1, -1);
    }
  }
  return s;
}

export function tomlToJson(text: string): unknown {
  const root: Record<string, unknown> = {};
  let current: Record<string, unknown> = root;
  for (const line of text.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const sec = trimmed.match(/^\[([^\]]+)\]$/);
    if (sec) {
      const name = sec[1]!.trim();
      if (!root[name] || typeof root[name] !== "object") root[name] = {};
      current = root[name] as Record<string, unknown>;
      continue;
    }
    const eq = trimmed.indexOf("=");
    if (eq < 0) continue;
    const key = trimmed.slice(0, eq).trim();
    const val = trimmed.slice(eq + 1).trim();
    current[key] = parseScalar(val);
  }
  return root;
}
