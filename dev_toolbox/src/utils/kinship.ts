import relationship from "relationship.js";

export type SpeakerSex = "any" | "male" | "female";

export interface KinshipSide {
  label: string;
  titles: string[];
  chains: string[];
}

export type KinshipResult =
  | { ok: true; titles: string[]; chains: string[]; bySex: KinshipSide[] | null; note: string }
  | { ok: false; error: string };

function sexes(sex: SpeakerSex): number[] {
  if (sex === "male") return [1];
  if (sex === "female") return [0];
  return [1, 0];
}

function unique(items: string[] | undefined): string[] {
  const out: string[] = [];
  for (const item of items ?? []) {
    const text = item.trim();
    if (text && !out.includes(text)) out.push(text);
  }
  return out;
}

function same(a: string[], b: string[]): boolean {
  return a.join("\n") === b.join("\n");
}

export function kinshipQuery(input: string, sex: SpeakerSex = "any"): KinshipResult {
  const text = input.trim().replace(/^我的/, "").replace(/\s+/g, "");
  if (!text) return { ok: false, error: "请输入称呼或关系，例如：舅舅、爸爸的妹妹的儿子" };

  const groups: KinshipSide[] = [];
  for (const code of sexes(sex)) {
    const titles = unique(relationship({ text, sex: code }));
    const chains = unique(relationship({ text, sex: code, type: "chain" }));
    if (!titles.length && !chains.length) continue;
    groups.push({ label: code === 1 ? "男" : "女", titles, chains });
  }
  if (!groups.length) {
    return { ok: false, error: "没有查到。可以换成「爸爸的弟弟」或「叔叔」这种说法" };
  }

  const collapsed = groups.length === 1 || (groups.length === 2 && same(groups[0].titles, groups[1].titles) && same(groups[0].chains, groups[1].chains));
  let note = "";
  if (sex === "any" && groups.length === 1) {
    note = groups[0].label === "男"
      ? "这个结果按男性来算。换成「我是女」查不到，多半是配偶那边的称呼。"
      : "这个结果按女性来算。换成「我是男」查不到，多半是配偶那边的称呼。";
  }

  const picked = collapsed ? groups[0] : null;
  return {
    ok: true,
    titles: picked ? picked.titles : unique(groups.flatMap((g) => g.titles)),
    chains: picked ? picked.chains : unique(groups.flatMap((g) => g.chains)),
    bySex: collapsed ? null : groups,
    note,
  };
}

export function formatKinship(result: Extract<KinshipResult, { ok: true }>): string {
  const titleLines = result.bySex
    ? result.bySex.map((row) => `${row.label}：${row.titles.join("、") || "无"}`)
    : [result.titles.join("、")];
  const chainLines = result.bySex
    ? result.bySex.map((row) => `${row.label}：${row.chains.join("、") || "无"}`)
    : [result.chains.join("、")];
  return [`称呼：${titleLines.join("；")}`, `关系：${chainLines.join("；")}`, result.note].filter(Boolean).join("\n");
}
