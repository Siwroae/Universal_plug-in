export type DiffKind = "same" | "added" | "removed";

export interface DiffLine {
  kind: DiffKind;
  left?: string;
  right?: string;
  leftNo?: number;
  rightNo?: number;
}

/** 基于 LCS 的行级文本对比 */
export function diffLines(leftText: string, rightText: string): DiffLine[] {
  const a = leftText.replace(/\r\n/g, "\n").split("\n");
  const b = rightText.replace(/\r\n/g, "\n").split("\n");
  const n = a.length;
  const m = b.length;
  const dp: number[][] = Array.from({ length: n + 1 }, () => Array(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i]![j] = a[i] === b[j] ? dp[i + 1]![j + 1]! + 1 : Math.max(dp[i + 1]![j]!, dp[i]![j + 1]!);
    }
  }
  const out: DiffLine[] = [];
  let i = 0;
  let j = 0;
  let leftNo = 1;
  let rightNo = 1;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      out.push({ kind: "same", left: a[i], right: b[j], leftNo: leftNo++, rightNo: rightNo++ });
      i++;
      j++;
    } else if (dp[i + 1]![j]! >= dp[i]![j + 1]!) {
      out.push({ kind: "removed", left: a[i], leftNo: leftNo++ });
      i++;
    } else {
      out.push({ kind: "added", right: b[j], rightNo: rightNo++ });
      j++;
    }
  }
  while (i < n) out.push({ kind: "removed", left: a[i++], leftNo: leftNo++ });
  while (j < m) out.push({ kind: "added", right: b[j++], rightNo: rightNo++ });
  return out;
}

export function unifiedDiff(leftText: string, rightText: string, leftName = "A", rightName = "B"): string {
  const lines = diffLines(leftText, rightText);
  const parts = [`--- ${leftName}`, `+++ ${rightName}`];
  for (const row of lines) {
    if (row.kind === "same") parts.push(` ${row.left ?? ""}`);
    else if (row.kind === "removed") parts.push(`-${row.left ?? ""}`);
    else parts.push(`+${row.right ?? ""}`);
  }
  return parts.join("\n");
}
