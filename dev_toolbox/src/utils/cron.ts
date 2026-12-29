export type CronField = "minute" | "hour" | "day" | "month" | "weekday";

export interface CronParts {
  minute: string;
  hour: string;
  day: string;
  month: string;
  weekday: string;
}

export function joinCron(p: CronParts): string {
  return `${p.minute} ${p.hour} ${p.day} ${p.month} ${p.weekday}`;
}

function parseField(field: string, min: number, max: number): number[] {
  if (field === "*") return Array.from({ length: max - min + 1 }, (_, i) => i + min);
  const out = new Set<number>();
  for (const part of field.split(",")) {
    const [range, stepRaw] = part.split("/");
    const step = stepRaw ? Number(stepRaw) : 1;
    if (range === "*") {
      for (let i = min; i <= max; i += step) out.add(i);
      continue;
    }
    const [a, b] = range.split("-").map(Number);
    const end = b ?? a;
    for (let i = a; i <= end; i += step) {
      if (i >= min && i <= max) out.add(i);
    }
  }
  return Array.from(out).sort((x, y) => x - y);
}

function weekdayJs(cronW: number): number {
  return cronW === 0 || cronW === 7 ? 0 : cronW;
}

export function nextCronDates(expr: string, count = 5, from = new Date()): Date[] {
  const parts = expr.trim().split(/\s+/);
  if (parts.length !== 5) throw new Error("请输入 5 段 Cron：分 时 日 月 周");
  const minutes = parseField(parts[0], 0, 59);
  const hours = parseField(parts[1], 0, 23);
  const days = parseField(parts[2], 1, 31);
  const months = parseField(parts[3], 1, 12);
  const weeks = parseField(parts[4], 0, 7).map(weekdayJs);
  const anyDay = parts[2] === "*";
  const anyWeek = parts[4] === "*";

  const cursor = new Date(from.getTime());
  cursor.setSeconds(0, 0);
  cursor.setMinutes(cursor.getMinutes() + 1);

  const result: Date[] = [];
  for (let i = 0; i < 366 * 24 * 60 && result.length < count; i++) {
    const m = cursor.getMonth() + 1;
    const d = cursor.getDate();
    const w = cursor.getDay();
    const h = cursor.getHours();
    const min = cursor.getMinutes();
    const monthOk = months.includes(m);
    const timeOk = hours.includes(h) && minutes.includes(min);
    const dayOk = anyDay || days.includes(d);
    const weekOk = anyWeek || weeks.includes(w);
    const dateOk = anyDay || anyWeek ? (dayOk && weekOk) : (dayOk || weekOk);
    if (monthOk && timeOk && dateOk) result.push(new Date(cursor));
    cursor.setMinutes(cursor.getMinutes() + 1);
  }
  return result;
}

export const cronPresets: { name: string; expr: string }[] = [
  { name: "每分钟", expr: "* * * * *" },
  { name: "每小时", expr: "0 * * * *" },
  { name: "每天 0 点", expr: "0 0 * * *" },
  { name: "每天 8:30", expr: "30 8 * * *" },
  { name: "工作日 9 点", expr: "0 9 * * 1-5" },
  { name: "每周一 9 点", expr: "0 9 * * 1" },
  { name: "每月 1 号", expr: "0 0 1 * *" },
];

function describeField(label: string, field: string, unit: string): string {
  if (field === "*") return `每${unit}`;
  if (field.includes("/")) {
    const [base, step] = field.split("/");
    return `${base === "*" ? `每${step}${unit}` : `${label} ${field}`}`;
  }
  if (field.includes("-") || field.includes(",")) return `${label}为 ${field}`;
  return `${label} ${field}`;
}

/** 简短中文释义（规则拼接，非完整自然语言）。 */
export function describeCron(expr: string): string {
  const parts = expr.trim().split(/\s+/);
  if (parts.length !== 5) return "请输入 5 段 Cron：分 时 日 月 周";
  const [minute, hour, day, month, weekday] = parts;
  const weekMap: Record<string, string> = {
    "0": "周日", "7": "周日", "1": "周一", "2": "周二", "3": "周三", "4": "周四", "5": "周五", "6": "周六",
    "1-5": "工作日",
  };
  const bits = [
    describeField("分", minute, "分钟"),
    describeField("时", hour, "小时"),
    day === "*" ? "每天" : `日 ${day}`,
    month === "*" ? "每月" : `月 ${month}`,
    weekday === "*" ? "" : (weekMap[weekday] || `周 ${weekday}`),
  ].filter(Boolean);
  return bits.join(" · ");
}
