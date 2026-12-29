export function countText(text: string) {
  const chars = [...text].length;
  const charsNoSpace = [...text.replace(/\s/g, "")].length;
  const lines = text ? text.replace(/\r\n/g, "\n").split("\n").length : 0;
  const cn = (text.match(/[\u4e00-\u9fff]/g) || []).length;
  const enWords = (text.match(/[A-Za-z0-9]+(?:'[A-Za-z]+)?/g) || []).length;
  const bytes = new TextEncoder().encode(text).length;
  const readMin = Math.max(1, Math.ceil((cn + enWords) / 400));
  return { chars, charsNoSpace, lines, cn, enWords, bytes, readMin };
}

export function cleanText(
  text: string,
  opts: {
    trimLines?: boolean;
    dropEmpty?: boolean;
    dedupe?: boolean;
    collapseSpace?: boolean;
  },
): string {
  let lines = text.replace(/\r\n/g, "\n").split("\n");
  if (opts.trimLines) lines = lines.map((l) => l.trim());
  if (opts.dropEmpty) lines = lines.filter((l) => l.length > 0);
  if (opts.collapseSpace) lines = lines.map((l) => l.replace(/\s+/g, " "));
  if (opts.dedupe) {
    const seen = new Set<string>();
    lines = lines.filter((l) => {
      if (seen.has(l)) return false;
      seen.add(l);
      return true;
    });
  }
  return lines.join("\n");
}

export function processList(
  text: string,
  action: "dedupe" | "sortAsc" | "sortDesc" | "number" | "commaToLines" | "linesToComma" | "prefix" | "suffix",
  affix = "",
): string {
  if (action === "commaToLines") {
    return text.split(/[,，;；]/).map((s) => s.trim()).filter(Boolean).join("\n");
  }
  let lines = text.replace(/\r\n/g, "\n").split("\n").map((l) => l.trim()).filter((l) => l.length > 0);
  if (action === "linesToComma") return lines.join(", ");
  if (action === "dedupe") {
    const seen = new Set<string>();
    lines = lines.filter((l) => (seen.has(l) ? false : (seen.add(l), true)));
  }
  if (action === "sortAsc") lines = [...lines].sort((a, b) => a.localeCompare(b, "zh"));
  if (action === "sortDesc") lines = [...lines].sort((a, b) => b.localeCompare(a, "zh"));
  if (action === "number") lines = lines.map((l, i) => `${i + 1}. ${l}`);
  if (action === "prefix") lines = lines.map((l) => `${affix}${l}`);
  if (action === "suffix") lines = lines.map((l) => `${l}${affix}`);
  return lines.join("\n");
}

export function csvToRows(csv: string, sep = ","): string[][] {
  const lines = csv.replace(/\r\n/g, "\n").split("\n").filter((l) => l.length);
  return lines.map((line) => {
    const cells: string[] = [];
    let cur = "";
    let inQ = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i]!;
      if (ch === '"') {
        if (inQ && line[i + 1] === '"') {
          cur += '"';
          i++;
        } else inQ = !inQ;
      } else if (ch === sep && !inQ) {
        cells.push(cur);
        cur = "";
      } else cur += ch;
    }
    cells.push(cur);
    return cells;
  });
}

export function rowsToCsv(rows: string[][], sep = ","): string {
  return rows
    .map((row) =>
      row
        .map((cell) => {
          const s = String(cell ?? "");
          if (/[",\n]/.test(s)) return `"${s.replace(/"/g, '""')}"`;
          return s;
        })
        .join(sep),
    )
    .join("\n");
}

export function csvToJson(csv: string): unknown[] {
  const rows = csvToRows(csv);
  if (!rows.length) return [];
  const headers = rows[0]!.map((h) => h.trim() || "col");
  return rows.slice(1).map((row) => {
    const obj: Record<string, string> = {};
    headers.forEach((h, i) => {
      obj[h] = row[i] ?? "";
    });
    return obj;
  });
}

export function jsonToCsv(text: string): string {
  const data = JSON.parse(text);
  if (!Array.isArray(data) || !data.length) throw new Error("需要非空 JSON 数组");
  const headers = Array.from(
    data.reduce((set: Set<string>, row) => {
      if (row && typeof row === "object") Object.keys(row).forEach((k) => set.add(k));
      return set;
    }, new Set<string>()),
  );
  const rows = [
    headers,
    ...data.map((row) =>
      headers.map((h) => {
        const v = row?.[h as keyof typeof row];
        return v == null ? "" : typeof v === "object" ? JSON.stringify(v) : String(v);
      }),
    ),
  ];
  return rowsToCsv(rows);
}

export function rowsToMarkdown(rows: string[][]): string {
  if (!rows.length) return "";
  const head = rows[0]!;
  const sep = head.map(() => "---");
  const body = rows.slice(1);
  const line = (r: string[]) => `| ${r.map((c) => String(c).replace(/\|/g, "\\|")).join(" | ")} |`;
  return [line(head), line(sep), ...body.map(line)].join("\n");
}
