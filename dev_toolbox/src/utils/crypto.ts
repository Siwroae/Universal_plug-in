import CryptoJS from "crypto-js";

export function md5(text: string): string {
  return CryptoJS.MD5(text).toString();
}

export function sha1(text: string): string {
  return CryptoJS.SHA1(text).toString();
}

export function sha256(text: string): string {
  return CryptoJS.SHA256(text).toString();
}

export function sha512(text: string): string {
  return CryptoJS.SHA512(text).toString();
}

export function hmacSha256(text: string, key: string): string {
  return CryptoJS.HmacSHA256(text, key).toString();
}

export function aesEncrypt(text: string, key: string, iv: string, hex = false): string {
  if (!key) throw new Error("请填写密钥");
  const k = CryptoJS.enc.Utf8.parse(key.padEnd(32, "0").slice(0, 32));
  const i = CryptoJS.enc.Utf8.parse((iv || key).padEnd(16, "0").slice(0, 16));
  const encrypted = CryptoJS.AES.encrypt(text, k, {
    iv: i,
    mode: CryptoJS.mode.CBC,
    padding: CryptoJS.pad.Pkcs7,
  });
  return hex ? encrypted.ciphertext.toString(CryptoJS.enc.Hex) : encrypted.toString();
}

export function aesDecrypt(text: string, key: string, iv: string, hex = false): string {
  if (!key) throw new Error("请填写密钥");
  const k = CryptoJS.enc.Utf8.parse(key.padEnd(32, "0").slice(0, 32));
  const i = CryptoJS.enc.Utf8.parse((iv || key).padEnd(16, "0").slice(0, 16));
  const cipher = hex
    ? CryptoJS.lib.CipherParams.create({ ciphertext: CryptoJS.enc.Hex.parse(text) })
    : text;
  const decrypted = CryptoJS.AES.decrypt(cipher as string, k, {
    iv: i,
    mode: CryptoJS.mode.CBC,
    padding: CryptoJS.pad.Pkcs7,
  });
  const out = decrypted.toString(CryptoJS.enc.Utf8);
  if (!out) throw new Error("解密失败，请检查密钥、IV 或密文格式");
  return out;
}

export function encodeBase64(text: string, urlSafe = false): string {
  let out = CryptoJS.enc.Base64.stringify(CryptoJS.enc.Utf8.parse(text));
  if (urlSafe) out = out.replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return out;
}

export function decodeBase64(text: string, urlSafe = false): string {
  let raw = text.trim();
  if (urlSafe) raw = raw.replace(/-/g, "+").replace(/_/g, "/");
  raw = padB64(raw);
  const words = CryptoJS.enc.Base64.parse(raw);
  const out = CryptoJS.enc.Utf8.stringify(words);
  if (!out && text.trim()) throw new Error("不是合法的 Base64 文本");
  return out;
}

export function toUnicode(text: string): string {
  return [...text].map((ch) => {
    const code = ch.codePointAt(0) ?? 0;
    if (code <= 127) return ch;
    if (code <= 0xffff) return `\\u${code.toString(16).padStart(4, "0")}`;
    // 非 BMP：输出成对 surrogate 的 \\uXXXX\\uXXXX，便于与 JSON 一致
    const cp = code - 0x10000;
    const hi = 0xd800 + (cp >> 10);
    const lo = 0xdc00 + (cp & 0x3ff);
    return `\\u${hi.toString(16)}\\u${lo.toString(16)}`;
  }).join("");
}

export function fromUnicode(text: string): string {
  return text.replace(/\\u([0-9a-fA-F]{4})/g, (_, hex) => String.fromCharCode(parseInt(hex, 16)));
}

export function toUtf8Bytes(text: string): string {
  return [...new TextEncoder().encode(text)].map((b) => b.toString(16).padStart(2, "0")).join(" ");
}

export function fromUtf8Bytes(text: string): string {
  const bytes = text.trim().split(/[\s,]+/).filter(Boolean).map((x) => parseInt(x, 16));
  if (bytes.some((n) => Number.isNaN(n))) throw new Error("请输入十六进制字节，如 e4 b8 ad");
  return new TextDecoder().decode(new Uint8Array(bytes));
}

export function describeAesKey(key: string): string {
  const bytes = new TextEncoder().encode(key).length;
  if (!key) return "请填写密钥";
  if (bytes < 32) return `当前 ${bytes} 字节，不足部分将用 "0" 补齐到 32（AES-256）`;
  if (bytes > 32) return `当前 ${bytes} 字节，将截取前 32 字节（AES-256）`;
  return "密钥长度正好 32 字节（AES-256）";
}

export function randomIv(len = 16): string {
  const chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
  let out = "";
  const arr = new Uint8Array(len);
  crypto.getRandomValues(arr);
  for (let i = 0; i < len; i++) out += chars[arr[i]! % chars.length];
  return out;
}

export function formatJwtClaims(payload: unknown): string[] {
  if (!payload || typeof payload !== "object") return [];
  const obj = payload as Record<string, unknown>;
  const lines: string[] = [];
  for (const key of ["iat", "exp", "nbf"]) {
    const v = obj[key];
    if (typeof v === "number") {
      const d = new Date(v * 1000);
      lines.push(`${key}: ${v} → ${Number.isNaN(d.getTime()) ? "无效时间" : d.toLocaleString()}`);
    }
  }
  return lines;
}

export function verifyJwtHs256(token: string, secret: string): { ok: boolean; message: string } {
  if (!secret) return { ok: false, message: "请填写密钥" };
  const parts = token.trim().split(".");
  if (parts.length !== 3) return { ok: false, message: "JWT 需为 header.payload.signature 三段" };
  const data = `${parts[0]}.${parts[1]}`;
  const hash = CryptoJS.HmacSHA256(data, secret);
  const b64url = hash
    .toString(CryptoJS.enc.Base64)
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
  if (b64url === parts[2]) return { ok: true, message: "HS256 签名校验通过" };
  return { ok: false, message: "签名不匹配（仅支持 HS256）" };
}

export function jwtExpiryInfo(payload: unknown): string {
  if (!payload || typeof payload !== "object") return "";
  const exp = (payload as Record<string, unknown>).exp;
  if (typeof exp !== "number") return "";
  const ms = exp * 1000 - Date.now();
  if (ms <= 0) return `已过期 ${Math.ceil(-ms / 1000)} 秒`;
  const h = Math.floor(ms / 3600000);
  const m = Math.floor((ms % 3600000) / 60000);
  const s = Math.floor((ms % 60000) / 1000);
  return `距过期还有 ${h}时 ${m}分 ${s}秒`;
}

function padB64(s: string): string {
  return s + "=".repeat((4 - (s.length % 4)) % 4);
}

export function decodeJwt(token: string): { header: unknown; payload: unknown; signature: string } {
  const parts = token.trim().split(".");
  if (parts.length < 2) throw new Error("JWT 至少需要 header.payload");
  const decode = (seg: string) => {
    const bin = atob(padB64(seg.replace(/-/g, "+").replace(/_/g, "/")));
    const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  };
  return {
    header: decode(parts[0]),
    payload: decode(parts[1]),
    signature: parts[2] ?? "",
  };
}

export function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function unescapeHtml(text: string): string {
  const map: Record<string, string> = {
    "&amp;": "&",
    "&lt;": "<",
    "&gt;": ">",
    "&quot;": '"',
    "&#39;": "'",
    "&apos;": "'",
    "&nbsp;": " ",
  };
  return text.replace(/&(?:amp|lt|gt|quot|apos|nbsp|#39);/g, (m) => map[m] ?? m);
}
