const S2T: Record<string, string> = {
  国: "國", 学: "學", 发: "發", 对: "對", 会: "會", 这: "這", 个: "個", 们: "們", 时: "時",
  间: "間", 来: "來", 说: "說", 为: "為", 过: "過", 还: "還", 从: "從", 与: "與", 后: "後",
  电: "電", 脑: "腦", 网: "網", 页: "頁", 码: "碼", 东: "東", 门: "門", 开: "開",
  关: "關", 长: "長", 书: "書", 车: "車", 头: "頭", 体: "體", 经: "經", 济: "濟", 产: "產",
  业: "業", 厂: "廠", 广: "廣", 儿: "兒", 孙: "孫", 气: "氣", 汉: "漢", 语: "語", 词: "詞",
  试: "試", 验: "驗", 证: "證", 实: "實", 现: "現", 点: "點", 线: "線", 图: "圖", 画: "畫",
  号: "號", 简: "簡", 复: "複", 杂: "雜", 乱: "亂", 软: "軟", 数: "數", 据: "據", 库: "庫",
  记: "記", 录: "錄", 历: "歷", 问: "問", 题: "題", 错: "錯", 误: "誤", 请: "請", 进: "進",
  输: "輸", 选: "選", 择: "擇", 换: "換", 转: "轉", 变: "變", 压: "壓", 缩: "縮", 扩: "擴",
  应: "應", 该: "該", 让: "讓", 给: "給", 买: "買", 卖: "賣", 钱: "錢", 银: "銀", 钟: "鐘",
  里: "裡", 内: "內", 无: "無", 爱: "愛", 乐: "樂", 听: "聽", 见: "見", 觉: "覺", 观: "觀",
  视: "視", 频: "頻", 响: "響", 声: "聲", 飞: "飛", 机: "機", 场: "場", 战: "戰", 争: "爭",
  团: "團", 队: "隊", 员: "員", 专: "專", 栏: "欄", 标: "標", 准: "準", 则: "則", 规: "規",
  范: "範", 类: "類", 总: "總", 计: "計", 统: "統", 办: "辦", 务: "務", 处: "處", 级: "級",
  别: "別", 区: "區", 县: "縣", 乡: "鄉", 镇: "鎮", 楼: "樓", 层: "層", 亿: "億", 万: "萬",
  两: "兩", 块: "塊", 优: "優", 势: "勢", 创: "創", 术: "術", 设: "設", 测: "測", 运: "運",
  维: "維", 护: "護", 监: "監", 报: "報", 户: "戶", 账: "賬", 权: "權", 注: "註", 册: "冊",
  删: "刪", 询: "詢", 导: "導", 预: "預", 览: "覽", 布: "佈", 审: "審", 驳: "駁", 确: "確",
  认: "認", 联: "聯", 系: "繫", 话: "話", 邮: "郵", 详: "詳", 细: "細", 帮: "幫", 于: "於",
  置: "置", 繁: "繁",
};

const T2S: Record<string, string> = Object.fromEntries(Object.entries(S2T).map(([s, t]) => [t, s]));

export function toTraditional(text: string): string {
  return [...text].map((ch) => S2T[ch] ?? ch).join("");
}

export function toSimplified(text: string): string {
  return [...text].map((ch) => T2S[ch] ?? ch).join("");
}

export function toFullWidth(text: string): string {
  return [...text].map((ch) => {
    const code = ch.charCodeAt(0);
    if (code === 32) return "　";
    if (code >= 33 && code <= 126) return String.fromCharCode(code + 65248);
    return ch;
  }).join("");
}

export function toHalfWidth(text: string): string {
  return [...text].map((ch) => {
    const code = ch.charCodeAt(0);
    if (code === 12288) return " ";
    if (code >= 65281 && code <= 65374) return String.fromCharCode(code - 65248);
    return ch;
  }).join("");
}

export function numberToRmb(n: number): string {
  if (!Number.isFinite(n) || n < 0 || n > 999999999999.99) throw new Error("金额需在 0 ~ 9999.9999 亿之间");
  const digits = "零壹贰叁肆伍陆柒捌玖";
  const intUnits = ["", "拾", "佰", "仟"];
  const secUnits = ["", "万", "亿"];
  const decUnits = ["角", "分"];
  const [intRaw, decRaw = ""] = n.toFixed(2).split(".");
  const intPart = intRaw.replace(/^0+/, "") || "0";

  if (intPart === "0" && decRaw === "00") return "零元整";

  let intText = "";
  const groups: string[] = [];
  for (let i = intPart.length; i > 0; i -= 4) groups.unshift(intPart.slice(Math.max(0, i - 4), i));
  groups.forEach((g, gi) => {
    let chunk = "";
    const padded = g.padStart(4, "0");
    [...padded].forEach((d, idx) => {
      const num = Number(d);
      const unit = intUnits[3 - idx];
      if (num === 0) {
        if (chunk && !chunk.endsWith("零")) chunk += "零";
      } else {
        chunk += digits[num] + unit;
      }
    });
    chunk = chunk.replace(/零+$/, "");
    const sec = secUnits[groups.length - 1 - gi];
    if (chunk) intText += chunk + sec;
    else if (sec === "亿" && intText) intText += "亿";
  });
  intText = intText.replace(/零+/g, "零").replace(/零(万|亿)/g, "$1").replace(/亿万/, "亿");
  if (!intText) intText = "零";

  let decText = "";
  if (decRaw === "00") decText = "整";
  else {
    [...decRaw].forEach((d, i) => {
      const num = Number(d);
      if (num) decText += digits[num] + decUnits[i];
      else if (i === 0 && decRaw[1] !== "0") decText += "零";
    });
  }
  return `${intText}元${decText}`;
}

export function toCamel(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+([a-z0-9])/g, (_, c) => c.toUpperCase())
    .replace(/^[A-Z]/, (c) => c.toLowerCase());
}

export function toPascal(text: string): string {
  const c = toCamel(text);
  return c.charAt(0).toUpperCase() + c.slice(1);
}

export function toSnake(text: string): string {
  return text
    .replace(/([a-z0-9])([A-Z])/g, "$1_$2")
    .replace(/[^a-zA-Z0-9]+/g, "_")
    .replace(/_+/g, "_")
    .replace(/^_|_$/g, "")
    .toLowerCase();
}

export function toKebab(text: string): string {
  return toSnake(text).replace(/_/g, "-");
}

export function titleCase(text: string): string {
  return text.toLowerCase().replace(/(^|[^a-zA-Z])([a-z])/g, (_, p, c) => p + c.toUpperCase());
}

export function hexToRgb(hex: string): { r: number; g: number; b: number } {
  const raw = hex.replace("#", "").trim();
  const full = raw.length === 3 ? raw.split("").map((c) => c + c).join("") : raw;
  if (!/^[0-9a-fA-F]{6}$/.test(full)) throw new Error("无效 HEX 颜色");
  return {
    r: parseInt(full.slice(0, 2), 16),
    g: parseInt(full.slice(2, 4), 16),
    b: parseInt(full.slice(4, 6), 16),
  };
}

export function rgbToHex(r: number, g: number, b: number): string {
  const clamp = (n: number) => Math.max(0, Math.min(255, Math.round(n)));
  return `#${[r, g, b].map((n) => clamp(n).toString(16).padStart(2, "0")).join("")}`;
}

export function rgbToHsl(r: number, g: number, b: number): { h: number; s: number; l: number } {
  r /= 255; g /= 255; b /= 255;
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const l = (max + min) / 2;
  if (max === min) return { h: 0, s: 0, l: Math.round(l * 100) };
  const d = max - min;
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
  let h = 0;
  if (max === r) h = (g - b) / d + (g < b ? 6 : 0);
  else if (max === g) h = (b - r) / d + 2;
  else h = (r - g) / d + 4;
  return { h: Math.round(h * 60), s: Math.round(s * 100), l: Math.round(l * 100) };
}
