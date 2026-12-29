export interface DeviceSpec {
  name: string;
  width: number;
  height: number;
  dpr: number;
  cssWidth: number;
  cssHeight: number;
  note: string;
}

export const deviceSpecs: DeviceSpec[] = [
  { name: "iPhone SE", width: 750, height: 1334, dpr: 2, cssWidth: 375, cssHeight: 667, note: "小屏参考" },
  { name: "iPhone 14 / 15", width: 1170, height: 2532, dpr: 3, cssWidth: 390, cssHeight: 844, note: "常见机型" },
  { name: "iPhone 14/15 Pro Max", width: 1290, height: 2796, dpr: 3, cssWidth: 430, cssHeight: 932, note: "大屏" },
  { name: "iPad", width: 1536, height: 2048, dpr: 2, cssWidth: 768, cssHeight: 1024, note: "平板" },
  { name: "iPad Pro 11\"", width: 1668, height: 2388, dpr: 2, cssWidth: 834, cssHeight: 1194, note: "平板" },
  { name: "Android 常见", width: 1080, height: 1920, dpr: 3, cssWidth: 360, cssHeight: 640, note: "设计稿常用" },
  { name: "Android 大屏", width: 1440, height: 3200, dpr: 3.5, cssWidth: 411, cssHeight: 914, note: "旗舰机" },
  { name: "桌面 1366", width: 1366, height: 768, dpr: 1, cssWidth: 1366, cssHeight: 768, note: "笔记本" },
  { name: "桌面 1920", width: 1920, height: 1080, dpr: 1, cssWidth: 1920, cssHeight: 1080, note: "全高清" },
];

export const uiRules = [
  { title: "设计稿基准", text: "移动端常用 375 / 390 CSS 像素宽度；切图按 2x 或 3x 导出。" },
  { title: "字号", text: "正文 14–16px，辅助 12px，标题 18–24px；行高约 1.4–1.6。" },
  { title: "间距", text: "常用 4 / 8 / 12 / 16 / 24 / 32 的 8pt 网格。" },
  { title: "圆角", text: "按钮 6–12px，卡片 12–16px，弹层 16–20px。" },
  { title: "安全区", text: "全面屏注意刘海与底部 Home Indicator，留足 padding。" },
  { title: "触控", text: "可点击区域建议不小于 44×44 CSS 像素。" },
];

export interface ColorItem {
  name: string;
  hex: string;
  desc?: string;
}

export const colorSchemes: { name: string; colors: string[]; usage: string }[] = [
  { name: "清新蓝绿", colors: ["#0f766e", "#14b8a6", "#99f6e4", "#f0fdfa", "#134e4a"], usage: "仪表盘 / SaaS" },
  { name: "暖琥珀", colors: ["#92400e", "#d97706", "#fbbf24", "#fffbeb", "#78350f"], usage: "品牌落地页" },
  { name: "午夜海军", colors: ["#0f172a", "#1e293b", "#38bdf8", "#e2e8f0", "#64748b"], usage: "开发者工具" },
  { name: "莓果粉", colors: ["#9f1239", "#e11d48", "#fb7185", "#fff1f2", "#881337"], usage: "电商 / 活动" },
  { name: "森绿", colors: ["#14532d", "#16a34a", "#86efac", "#f0fdf4", "#052e16"], usage: "自然 / 健康" },
  { name: "极简灰", colors: ["#111827", "#374151", "#9ca3af", "#f3f4f6", "#ffffff"], usage: "文档 / 后台" },
  { name: "日落橙", colors: ["#7c2d12", "#ea580c", "#fdba74", "#fff7ed", "#431407"], usage: "餐饮 / 旅行" },
  { name: "葡萄紫", colors: ["#4c1d95", "#7c3aed", "#c4b5fd", "#f5f3ff", "#2e1065"], usage: "创意 / 教育" },
];

export const gradients: { name: string; css: string }[] = [
  { name: "霞光", css: "linear-gradient(135deg, #f093fb 0%, #f5576c 100%)" },
  { name: "海洋", css: "linear-gradient(135deg, #4facfe 0%, #00f2fe 100%)" },
  { name: "日落", css: "linear-gradient(135deg, #fa709a 0%, #fee140 100%)" },
  { name: "薄荷", css: "linear-gradient(135deg, #43e97b 0%, #38f9d7 100%)" },
  { name: "紫雾", css: "linear-gradient(135deg, #a18cd1 0%, #fbc2eb 100%)" },
  { name: "深空", css: "linear-gradient(135deg, #0c3483 0%, #a2b6df 100%, #6b8cce 100%)" },
  { name: "琥珀", css: "linear-gradient(135deg, #f6d365 0%, #fda085 100%)" },
  { name: "石墨", css: "linear-gradient(135deg, #434343 0%, #000000 100%)" },
  { name: "青柠", css: "linear-gradient(135deg, #c1dfc4 0%, #deecdd 100%)" },
  { name: "火焰", css: "linear-gradient(135deg, #ff9a9e 0%, #fecfef 99%, #fecfef 100%)" },
  { name: "靛青", css: "linear-gradient(120deg, #89f7fe 0%, #66a6ff 100%)" },
  { name: "墨绿", css: "linear-gradient(to top, #0ba360 0%, #3cba92 100%)" },
];

export const cnColors: ColorItem[] = [
  { name: "朱红", hex: "#FF461F", desc: "中国传统" },
  { name: "丹色", hex: "#FF4E20" },
  { name: "妃色", hex: "#ED5736" },
  { name: "茜色", hex: "#CB3A56" },
  { name: "桃红", hex: "#F47983" },
  { name: "海棠红", hex: "#DB5A6B" },
  { name: "石榴红", hex: "#F20C00" },
  { name: "樱桃色", hex: "#C93756" },
  { name: "胭脂", hex: "#9D2933" },
  { name: "绛紫", hex: "#8C4356" },
  { name: "藕荷", hex: "#E4C6D0" },
  { name: "丁香", hex: "#CCA4E3" },
  { name: "青莲", hex: "#8B2671" },
  { name: "紫色", hex: "#8D4BBB" },
  { name: "宝蓝", hex: "#4B5CC4" },
  { name: "靛青", hex: "#177CB0" },
  { name: "群青", hex: "#2E4E7E" },
  { name: "蔚蓝", hex: "#70F3FF" },
  { name: "石青", hex: "#1685A9" },
  { name: "碧色", hex: "#1CDBC7" },
  { name: "翠绿", hex: "#00BC12" },
  { name: "葱绿", hex: "#0AA344" },
  { name: "竹青", hex: "#789262" },
  { name: "松花", hex: "#BCE672" },
  { name: "柳黄", hex: "#C9DD22" },
  { name: "缃色", hex: "#F0C239" },
  { name: "姜黄", hex: "#FFC773" },
  { name: "金色", hex: "#F2BE45" },
  { name: "茶色", hex: "#B35C44" },
  { name: "栗色", hex: "#60281E" },
  { name: "玄色", hex: "#622A1D" },
  { name: "墨色", hex: "#50616D" },
];

export const jpColors: ColorItem[] = [
  { name: "桜色", hex: "#FEDFE1", desc: "さくらいろ" },
  { name: "撫子", hex: "#DC9FB4", desc: "なでしこ" },
  { name: "紅梅", hex: "#E87A90", desc: "こうばい" },
  { name: "蘇芳", hex: "#9E3A3F", desc: "すおう" },
  { name: "茜色", hex: "#B7282E", desc: "あかねいろ" },
  { name: "朱色", hex: "#E83015", desc: "しゅいろ" },
  { name: "樺色", hex: "#C1654A", desc: "かばいろ" },
  { name: "黄蘗", hex: "#F5E56B", desc: "きはだ" },
  { name: "菜の花", hex: "#FFCB4A", desc: "なのはな" },
  { name: "若葉", hex: "#B9D08B", desc: "わかば" },
  { name: "萌黄", hex: "#A5C147", desc: "もえぎ" },
  { name: "若竹", hex: "#7BA23F", desc: "わかたけ" },
  { name: "青磁", hex: "#7EBEA5", desc: "せいじ" },
  { name: "白群", hex: "#83CCD2", desc: "びゃくぐん" },
  { name: "縹色", hex: "#2A83A2", desc: "はなだいろ" },
  { name: "瑠璃", hex: "#005CAF", desc: "るり" },
  { name: "紺青", hex: "#133960", desc: "こんじょう" },
  { name: "藤紫", hex: "#8B81C3", desc: "ふじむらさき" },
  { name: "江戸紫", hex: "#745399", desc: "えどむらさき" },
  { name: "紫苑", hex: "#867BA9", desc: "しおん" },
  { name: "墨色", hex: "#1C1C1C", desc: "すみいろ" },
  { name: "銀鼠", hex: "#91989F", desc: "ぎんねず" },
  { name: "生成り", hex: "#F2F2B0", desc: "きなり" },
  { name: "練色", hex: "#EDE4D9", desc: "ねりいろ" },
];

export function webSafeColors(): string[] {
  const steps = [0, 51, 102, 153, 204, 255];
  const out: string[] = [];
  for (const r of steps) {
    for (const g of steps) {
      for (const b of steps) {
        out.push(`#${[r, g, b].map((n) => n.toString(16).padStart(2, "0")).join("")}`);
      }
    }
  }
  return out;
}

export const paletteRows: { name: string; hex: string }[] = [
  { name: "Black", hex: "#000000" },
  { name: "White", hex: "#FFFFFF" },
  { name: "Red", hex: "#FF0000" },
  { name: "Lime", hex: "#00FF00" },
  { name: "Blue", hex: "#0000FF" },
  { name: "Yellow", hex: "#FFFF00" },
  { name: "Cyan", hex: "#00FFFF" },
  { name: "Magenta", hex: "#FF00FF" },
  { name: "Silver", hex: "#C0C0C0" },
  { name: "Gray", hex: "#808080" },
  { name: "Maroon", hex: "#800000" },
  { name: "Olive", hex: "#808000" },
  { name: "Green", hex: "#008000" },
  { name: "Purple", hex: "#800080" },
  { name: "Teal", hex: "#008080" },
  { name: "Navy", hex: "#000080" },
  { name: "Orange", hex: "#FFA500" },
  { name: "Pink", hex: "#FFC0CB" },
  { name: "Brown", hex: "#A52A2A" },
  { name: "Gold", hex: "#FFD700" },
  { name: "Coral", hex: "#FF7F50" },
  { name: "Tomato", hex: "#FF6347" },
  { name: "SkyBlue", hex: "#87CEEB" },
  { name: "DodgerBlue", hex: "#1E90FF" },
  { name: "SlateGray", hex: "#708090" },
  { name: "DimGray", hex: "#696969" },
  { name: "Ivory", hex: "#FFFFF0" },
  { name: "Beige", hex: "#F5F5DC" },
  { name: "Khaki", hex: "#F0E68C" },
  { name: "Lavender", hex: "#E6E6FA" },
];
