export type CategoryId =
  | "json"
  | "codec"
  | "format"
  | "convert"
  | "frontend"
  | "dev"
  | "office"
  | "life"
  | "ref";

export interface ToolDef {
  id: string;
  name: string;
  desc: string;
  category: CategoryId;
  keywords: string;
  accent: string;
}

export interface CategoryDef {
  id: CategoryId;
  name: string;
  desc: string;
}

export const categories: CategoryDef[] = [
  { id: "json", name: "JSON", desc: "解析、格式化、对比与实体转换" },
  { id: "codec", name: "编码加密", desc: "Base64、哈希、AES、JWT" },
  { id: "format", name: "格式化", desc: "SQL / HTML / CSS / XML 美化压缩" },
  { id: "convert", name: "文本转换", desc: "时间戳、人民币、拼音、繁简" },
  { id: "frontend", name: "前端 WEB", desc: "尺寸规范、配色、图片与 CSS 生成" },
  { id: "dev", name: "开发辅助", desc: "正则、Diff、Markdown、假数据" },
  { id: "office", name: "办公文本", desc: "字数统计、清洗、列表与 CSV" },
  { id: "life", name: "生活工具", desc: "换算、个税房贷、日期、记事与倒数日" },
  { id: "ref", name: "速查手册", desc: "HTTP 状态码与 ASCII 对照表" },
];

export const tools: ToolDef[] = [
  { id: "json-format", name: "JSON 格式化", desc: "校验、美化、压缩、转义，定位语法错误", category: "json", keywords: "json 解析 格式化 校验 压缩 转义", accent: "#e8a317" },
  { id: "json-tree", name: "JSON 视图", desc: "树形展开，查看类型、层级和路径", category: "json", keywords: "json 树 视图 层级 路径", accent: "#f0b429" },
  { id: "json-compare", name: "JSON 对比视图", desc: "双栏树形对比，高亮增删改并列出差异", category: "json", keywords: "json 对比 视图 双栏 树 diff", accent: "#ea580c" },
  { id: "json-code", name: "JSON 转实体", desc: "生成 TypeScript / Java / C# / Go / Python", category: "json", keywords: "json 实体 类 typescript java csharp go python", accent: "#b45309" },
  { id: "xml-json", name: "XML 与 JSON", desc: "XML 和 JSON 互相转换", category: "json", keywords: "xml json 互转", accent: "#ca8a04" },
  { id: "yaml-json", name: "YAML / TOML", desc: "JSON 与 YAML、简易 TOML 互转", category: "json", keywords: "yaml toml json 配置", accent: "#a16207" },

  { id: "base64", name: "Base64", desc: "文本 Base64 编码 / 解码，支持 URL-safe", category: "codec", keywords: "base64 编码 解码 url-safe", accent: "#0ea5a4" },
  { id: "url", name: "URL 编解码", desc: "解决中文 GET 参数乱码", category: "codec", keywords: "url encode decode 转码", accent: "#14b8a6" },
  { id: "url-query", name: "URL Query 编辑", desc: "解析 query 为表格，改完再拼回", category: "codec", keywords: "url query 参数 表格", accent: "#0d9488" },
  { id: "hash", name: "哈希 / 散列", desc: "MD5、SHA1、SHA256、SHA512、HMAC-SHA256", category: "codec", keywords: "md5 sha 哈希 hash hmac", accent: "#0d9488" },
  { id: "aes", name: "AES 加解密", desc: "AES-256-CBC 加密解密，支持 Base64 / Hex", category: "codec", keywords: "aes 加密 解密", accent: "#0f766e" },
  { id: "jwt", name: "JWT 解析", desc: "解码 Header / Payload / Signature，展示时间声明", category: "codec", keywords: "jwt token 解析", accent: "#115e59" },
  { id: "unicode", name: "Unicode / UTF-8", desc: "中文与 Unicode、UTF-8 字节互转", category: "codec", keywords: "unicode utf8 编码 汉字", accent: "#134e4a" },
  { id: "html-escape", name: "HTML 转义", desc: "HTML 实体编码与还原", category: "codec", keywords: "html escape 转义 实体", accent: "#2dd4bf" },

  { id: "sql-format", name: "SQL 格式化", desc: "SQL 美化与压缩成一行", category: "format", keywords: "sql 格式化 美化 压缩", accent: "#3b82f6" },
  { id: "html-format", name: "HTML 格式化", desc: "HTML 美化与压缩", category: "format", keywords: "html 格式化 压缩", accent: "#2563eb" },
  { id: "css-format", name: "CSS 格式化", desc: "CSS 美化与压缩", category: "format", keywords: "css 格式化 压缩 minify", accent: "#1d4ed8" },
  { id: "xml-format", name: "XML 格式化", desc: "XML 美化与压缩", category: "format", keywords: "xml 格式化 压缩", accent: "#1e40af" },

  { id: "timestamp", name: "时间戳转换", desc: "Unix 秒/毫秒与日期互转", category: "convert", keywords: "时间戳 unix 日期 转换", accent: "#f97316" },
  { id: "rmb", name: "人民币大小写", desc: "数字金额转中文大写", category: "convert", keywords: "人民币 大写 金额", accent: "#ea580c" },
  { id: "case", name: "英文大小写", desc: "全大写、全小写、首字母、驼峰、蛇形", category: "convert", keywords: "大小写 camel snake 驼峰", accent: "#c2410c" },
  { id: "width", name: "全角半角", desc: "全角与半角字符互转", category: "convert", keywords: "全角 半角 转换", accent: "#9a3412" },
  { id: "pinyin", name: "汉字拼音", desc: "汉字转拼音，支持声调与首字母", category: "convert", keywords: "拼音 汉字 注音", accent: "#fb923c" },
  { id: "zh", name: "繁简转换", desc: "简体与繁体常用字转换", category: "convert", keywords: "繁体 简体 转换", accent: "#fdba74" },
  { id: "color", name: "颜色工具", desc: "HEX / RGB / HSL 互转与预览", category: "convert", keywords: "颜色 hex rgb hsl 选择器", accent: "#fb7185" },

  { id: "ui-spec", name: "UI 尺寸规范", desc: "移动端 / 桌面常见分辨率与设计规范", category: "frontend", keywords: "ui 尺寸 规范 手机 设计稿", accent: "#0ea5e9" },
  { id: "unit-convert", name: "尺寸单位换算", desc: "px / rem / em / vw / vh 互转", category: "frontend", keywords: "px rem em vw vh 换算", accent: "#0284c7" },
  { id: "flex-editor", name: "Flex 编辑器", desc: "可视化生成 Flexbox 布局代码", category: "frontend", keywords: "flex flexbox 布局 编辑器", accent: "#0369a1" },
  { id: "color-scheme", name: "常用色彩搭配", desc: "常用网页配色方案一键复制", category: "frontend", keywords: "配色 搭配 scheme", accent: "#e11d48" },
  { id: "palette", name: "在线调色板", desc: "常用网页色与颜色选择器", category: "frontend", keywords: "调色板 palette 颜色", accent: "#f43f5e" },
  { id: "gradient", name: "常用渐变色", desc: "精选 CSS 渐变，一键复制", category: "frontend", keywords: "渐变 gradient css", accent: "#ec4899" },
  { id: "trad-color", name: "中日传统色彩", desc: "中国传统色与日本传统色对照", category: "frontend", keywords: "传统色 中国 日本", accent: "#db2777" },
  { id: "web-safe", name: "WEB 安全色", desc: "216 色 WEB 安全色一览", category: "frontend", keywords: "安全色 websafe", accent: "#be185d" },
  { id: "image-picker", name: "图片取色器", desc: "上传图片点击取色，提取主色", category: "frontend", keywords: "取色 识色 图片 颜色", accent: "#7c3aed" },
  { id: "sprite", name: "精灵图生成器", desc: "多图拼合 CSS Sprite 并导出", category: "frontend", keywords: "精灵图 sprite css", accent: "#6d28d9" },
  { id: "image-convert", name: "图像格式转换", desc: "批量 PNG / JPEG / WebP 互转", category: "frontend", keywords: "图片 格式 转换 webp jpeg 批量", accent: "#5b21b6" },
  { id: "image-overlay", name: "图片叠加", desc: "底图与前景叠加、调透明度", category: "frontend", keywords: "图片 叠加 合成 overlay", accent: "#4c1d95" },
  { id: "image-base64", name: "图片转 Base64", desc: "图片转 Data URL / Base64", category: "frontend", keywords: "图片 base64 dataurl", accent: "#8b5cf6" },
  { id: "image-compress", name: "图片压缩", desc: "批量 JPEG / WebP 质量压缩下载", category: "frontend", keywords: "图片 压缩 jpg png 批量", accent: "#a855f7" },
  { id: "image-resize", name: "图片尺寸修改", desc: "批量按宽高缩放图片", category: "frontend", keywords: "图片 尺寸 缩放 resize 批量", accent: "#c026d3" },
  { id: "icon-gen", name: "图标生成器", desc: "图片转多尺寸 ICO / PNG，也可生成 SVG", category: "frontend", keywords: "图标 ico png svg icon favicon", accent: "#0891b2" },
  { id: "css-neon", name: "CSS 霓虹灯", desc: "文字/边框发光、颜色、脉动动画与 CSS 生成", category: "frontend", keywords: "霓虹灯 neon css 发光", accent: "#06b6d4" },
  { id: "css-3d-card", name: "3D 卡片生成器", desc: "3D 翻转卡片 CSS 生成", category: "frontend", keywords: "3d 卡片 flip css", accent: "#0e7490" },

  { id: "regex", name: "正则测试", desc: "实时匹配、替换、捕获组与常用模板", category: "dev", keywords: "正则 regex 测试 替换", accent: "#8b5cf6" },
  { id: "text-diff", name: "文本 Diff", desc: "左右文本行级对比，导出 unified diff", category: "dev", keywords: "diff 文本 对比 代码", accent: "#7c3aed" },
  { id: "markdown", name: "Markdown 预览", desc: "编辑 Markdown，实时预览并导出 HTML", category: "dev", keywords: "markdown md 预览", accent: "#6d28d9" },
  { id: "fake-data", name: "随机测试数据", desc: "生成中文假用户 JSON 与占位段落", category: "dev", keywords: "假数据 mock lorem 测试", accent: "#5b21b6" },
  { id: "cron", name: "Cron 生成", desc: "可视化生成 Cron，预览下次执行", category: "dev", keywords: "cron 定时 表达式", accent: "#7c3aed" },
  { id: "qrcode", name: "二维码", desc: "文本生成二维码并下载", category: "dev", keywords: "二维码 qrcode", accent: "#6d28d9" },
  { id: "password", name: "密码生成", desc: "可配置强度的随机密码", category: "dev", keywords: "密码 随机 生成", accent: "#5b21b6" },
  { id: "uuid", name: "UUID 生成", desc: "批量生成 UUID v4", category: "dev", keywords: "uuid guid 生成", accent: "#4c1d95" },

  { id: "word-count", name: "字数统计", desc: "中英字符、行数、阅读时长估算", category: "office", keywords: "字数 统计 阅读", accent: "#0f766e" },
  { id: "text-clean", name: "文本清洗", desc: "去空行、去重、去首尾空格", category: "office", keywords: "清洗 去重 空行", accent: "#0d9488" },
  { id: "list-process", name: "列表处理", desc: "排序去重、编号、逗号与换行互转", category: "office", keywords: "列表 排序 编号", accent: "#14b8a6" },
  { id: "csv-json", name: "CSV / 表格", desc: "CSV 与 JSON 互转，复制 Markdown 表", category: "office", keywords: "csv json 表格 markdown", accent: "#2dd4bf" },

  { id: "life-unit", name: "生活单位换算", desc: "长度重量温度面积与数据容量换算", category: "life", keywords: "单位 换算 温度 kb mb", accent: "#f59e0b" },
  { id: "countdown", name: "倒数日", desc: "本地纪念日与倒数提醒", category: "life", keywords: "倒数日 纪念日", accent: "#f97316" },
  { id: "todo", name: "简易待办", desc: "本地待办清单，支持置顶", category: "life", keywords: "待办 todo 清单", accent: "#ea580c" },
  { id: "random-pick", name: "随机决策", desc: "从选项中随机抽取", category: "life", keywords: "随机 抽签 决策", accent: "#dc2626" },
  { id: "pomodoro", name: "番茄钟", desc: "专注倒计时与系统通知", category: "life", keywords: "番茄钟 专注 计时", accent: "#b91c1c" },
  { id: "date-calc", name: "日期计算", desc: "相差天数、年龄、加减天数与工作日", category: "life", keywords: "日期 年龄 工作日 相差", accent: "#d97706" },
  { id: "income-tax", name: "个人所得税", desc: "工资薪金累计预扣与税后收入", category: "life", keywords: "个税 工资 税率 税后", accent: "#c2410c" },
  { id: "mortgage", name: "房贷计算", desc: "等额本息与等额本金月供", category: "life", keywords: "房贷 月供 等额本息 等额本金", accent: "#9a3412" },
  { id: "kinship", name: "亲戚称呼", desc: "关系链和称呼互查，覆盖常见辈分", category: "life", keywords: "亲戚 称呼 辈分 舅舅 姑姑 堂哥", accent: "#b45309" },
  { id: "id-card", name: "身份证解析", desc: "本机校验并查看生日、性别、地区", category: "life", keywords: "身份证 校验 生日 性别", accent: "#92400e" },
  { id: "bill-split", name: "分账与百分比", desc: "AA 分账、小费与百分比换算", category: "life", keywords: "aa 分账 百分比 小费", accent: "#ea580c" },
  { id: "bmi", name: "BMI 计算", desc: "身高体重与中国成人分级", category: "life", keywords: "bmi 体重 身高 健康", accent: "#f59e0b" },
  { id: "notepad", name: "本地记事本", desc: "自动保存，关闭后再开仍在", category: "life", keywords: "记事本 笔记 备忘", accent: "#ca8a04" },
  { id: "media-parse", name: "链接解析", desc: "粘贴公开分享链接，解析并保存视频或图片", category: "life", keywords: "抖音 tiktok 小红书 微博 b站 解析 下载", accent: "#0369a1" },

  { id: "http-status", name: "HTTP 状态码", desc: "常用 HTTP 状态码对照表", category: "ref", keywords: "http 状态码 status", accent: "#64748b" },
  { id: "ascii", name: "ASCII 码表", desc: "ASCII 对照与字符查询", category: "ref", keywords: "ascii 码表", accent: "#475569" },
];

export function getTool(id: string): ToolDef | undefined {
  return tools.find((t) => t.id === id);
}

export function searchTools(q: string): ToolDef[] {
  const s = q.trim().toLowerCase();
  if (!s) return tools;
  return tools.filter((t) =>
    `${t.name} ${t.desc} ${t.keywords}`.toLowerCase().includes(s),
  );
}
