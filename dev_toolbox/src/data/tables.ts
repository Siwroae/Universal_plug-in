export const httpStatuses = [
  { code: 100, name: "Continue", desc: "继续发送请求体" },
  { code: 101, name: "Switching Protocols", desc: "协议切换" },
  { code: 200, name: "OK", desc: "请求成功" },
  { code: 201, name: "Created", desc: "资源已创建" },
  { code: 202, name: "Accepted", desc: "已接受，尚未处理完" },
  { code: 203, name: "Non-Authoritative Information", desc: "非权威信息" },
  { code: 204, name: "No Content", desc: "成功但无返回体" },
  { code: 206, name: "Partial Content", desc: "部分内容（断点续传）" },
  { code: 207, name: "Multi-Status", desc: "多状态（WebDAV）" },
  { code: 300, name: "Multiple Choices", desc: "多种选择" },
  { code: 301, name: "Moved Permanently", desc: "永久重定向" },
  { code: 302, name: "Found", desc: "临时重定向" },
  { code: 303, name: "See Other", desc: "查看其它地址" },
  { code: 304, name: "Not Modified", desc: "缓存未过期" },
  { code: 307, name: "Temporary Redirect", desc: "临时重定向且方法不变" },
  { code: 308, name: "Permanent Redirect", desc: "永久重定向且方法不变" },
  { code: 400, name: "Bad Request", desc: "请求参数错误" },
  { code: 401, name: "Unauthorized", desc: "未认证" },
  { code: 403, name: "Forbidden", desc: "无权限" },
  { code: 404, name: "Not Found", desc: "资源不存在" },
  { code: 405, name: "Method Not Allowed", desc: "方法不允许" },
  { code: 408, name: "Request Timeout", desc: "请求超时" },
  { code: 409, name: "Conflict", desc: "资源冲突" },
  { code: 410, name: "Gone", desc: "资源已永久移除" },
  { code: 413, name: "Payload Too Large", desc: "请求体过大" },
  { code: 415, name: "Unsupported Media Type", desc: "不支持的媒体类型" },
  { code: 418, name: "I'm a teapot", desc: "茶壶拒冲咖啡（彩蛋）" },
  { code: 422, name: "Unprocessable Entity", desc: "语义错误，无法处理" },
  { code: 429, name: "Too Many Requests", desc: "请求过于频繁" },
  { code: 451, name: "Unavailable For Legal Reasons", desc: "因法律原因不可用" },
  { code: 500, name: "Internal Server Error", desc: "服务器内部错误" },
  { code: 501, name: "Not Implemented", desc: "尚未实现" },
  { code: 502, name: "Bad Gateway", desc: "网关错误" },
  { code: 503, name: "Service Unavailable", desc: "服务不可用" },
  { code: 504, name: "Gateway Timeout", desc: "网关超时" },
  { code: 507, name: "Insufficient Storage", desc: "存储空间不足" },
];

const CTRL_NAMES: Record<number, string> = {
  0: "NUL", 1: "SOH", 2: "STX", 3: "ETX", 4: "EOT", 5: "ENQ", 6: "ACK", 7: "BEL",
  8: "BS", 9: "TAB / HT", 10: "LF / NL", 11: "VT", 12: "FF", 13: "CR", 14: "SO", 15: "SI",
  16: "DLE", 17: "DC1", 18: "DC2", 19: "DC3", 20: "DC4", 21: "NAK", 22: "SYN", 23: "ETB",
  24: "CAN", 25: "EM", 26: "SUB", 27: "ESC", 28: "FS", 29: "GS", 30: "RS", 31: "US",
  32: "SPACE", 127: "DEL",
};

export function asciiRows() {
  return Array.from({ length: 128 }, (_, code) => {
    let char = "";
    if (CTRL_NAMES[code]) char = CTRL_NAMES[code];
    else char = String.fromCharCode(code);
    return {
      code,
      hex: `0x${code.toString(16).toUpperCase().padStart(2, "0")}`,
      oct: `0${code.toString(8).padStart(3, "0")}`,
      char,
    };
  });
}
