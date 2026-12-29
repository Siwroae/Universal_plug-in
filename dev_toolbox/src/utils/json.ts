export interface JsonError {
  message: string;
  line?: number;
  column?: number;
}

export function locateJsonError(text: string, error: unknown): JsonError {
  const raw = error instanceof Error ? error.message : String(error);
  const match = raw.match(/position\s+(\d+)/i);
  if (match) {
    const pos = Number(match[1]);
    const before = text.slice(0, pos);
    const line = before.split("\n").length;
    const column = before.length - before.lastIndexOf("\n");
    return { message: raw, line, column };
  }
  return { message: raw };
}

export function parseJson(text: string): { ok: true; value: unknown } | { ok: false; error: JsonError } {
  const trimmed = text.trim();
  if (!trimmed) return { ok: false, error: { message: "请先输入 JSON" } };
  try {
    return { ok: true, value: JSON.parse(trimmed) };
  } catch (e) {
    return { ok: false, error: locateJsonError(trimmed, e) };
  }
}

export function formatJson(text: string, indent = 2): { ok: true; text: string } | { ok: false; error: JsonError } {
  const parsed = parseJson(text);
  if (!parsed.ok) return parsed;
  return { ok: true, text: JSON.stringify(parsed.value, null, indent) };
}

export function minifyJson(text: string): { ok: true; text: string } | { ok: false; error: JsonError } {
  const parsed = parseJson(text);
  if (!parsed.ok) return parsed;
  return { ok: true, text: JSON.stringify(parsed.value) };
}

export function escapeJson(text: string): string {
  return JSON.stringify(text);
}

export function unescapeJson(text: string): { ok: true; text: string } | { ok: false; error: JsonError } {
  const trimmed = text.trim();
  try {
    const value = JSON.parse(trimmed);
    if (typeof value !== "string") {
      return { ok: false, error: { message: "请输入被转义后的 JSON 字符串，例如 \"hello\\nworld\"" } };
    }
    return { ok: true, text: value };
  } catch (e) {
    return { ok: false, error: locateJsonError(trimmed, e) };
  }
}

export type DiffKind = "same" | "added" | "removed" | "changed";

export interface DiffNode {
  path: string;
  kind: DiffKind;
  left?: unknown;
  right?: unknown;
  children?: DiffNode[];
}

function isPlainObject(v: unknown): v is Record<string, unknown> {
  return !!v && typeof v === "object" && !Array.isArray(v);
}

export function diffJson(left: unknown, right: unknown, path = "$"): DiffNode {
  if (Object.is(left, right) || JSON.stringify(left) === JSON.stringify(right)) {
    return { path, kind: "same", left, right };
  }
  if (isPlainObject(left) && isPlainObject(right)) {
    const keys = Array.from(new Set([...Object.keys(left), ...Object.keys(right)])).sort();
    const children = keys.map((key) => {
      if (!(key in left)) return { path: `${path}.${key}`, kind: "added" as const, right: right[key] };
      if (!(key in right)) return { path: `${path}.${key}`, kind: "removed" as const, left: left[key] };
      return diffJson(left[key], right[key], `${path}.${key}`);
    });
    const kind = children.every((c) => c.kind === "same") ? "same" : "changed";
    return { path, kind, left, right, children };
  }
  if (Array.isArray(left) && Array.isArray(right)) {
    const max = Math.max(left.length, right.length);
    const children: DiffNode[] = [];
    for (let i = 0; i < max; i++) {
      if (i >= left.length) children.push({ path: `${path}[${i}]`, kind: "added", right: right[i] });
      else if (i >= right.length) children.push({ path: `${path}[${i}]`, kind: "removed", left: left[i] });
      else children.push(diffJson(left[i], right[i], `${path}[${i}]`));
    }
    const kind = children.every((c) => c.kind === "same") ? "same" : "changed";
    return { path, kind, left, right, children };
  }
  return { path, kind: "changed", left, right };
}

export function collectDiffKinds(node: DiffNode): Record<string, DiffKind> {
  const map: Record<string, DiffKind> = {};
  const walk = (n: DiffNode) => {
    if (n.kind !== "same") map[n.path] = n.kind;
    n.children?.forEach(walk);
  };
  walk(node);
  return map;
}

export function flattenDiff(node: DiffNode): DiffNode[] {
  const out: DiffNode[] = [];
  const walk = (n: DiffNode) => {
    if (!n.children || n.kind === "added" || n.kind === "removed" || (n.kind === "changed" && !n.children)) {
      if (n.kind !== "same") out.push(n);
    }
    n.children?.forEach(walk);
  };
  walk(node);
  return out.filter((n) => n.kind !== "same");
}

export function jsonType(value: unknown): string {
  if (value === null) return "null";
  if (Array.isArray(value)) return "array";
  return typeof value;
}

export function previewValue(value: unknown): string {
  if (value === null) return "null";
  if (typeof value === "string") return value.length > 80 ? `${value.slice(0, 80)}…` : value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value)) return `Array(${value.length})`;
  if (typeof value === "object") return `Object(${Object.keys(value as object).length})`;
  return String(value);
}
