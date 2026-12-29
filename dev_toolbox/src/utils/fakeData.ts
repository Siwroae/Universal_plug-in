const SURNAMES = "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜".split("");
const GIVEN = "伟芳娜敏静丽强磊军洋勇艳杰涛超秀英霞平刚桂英".split("");
const CITIES = ["北京", "上海", "广州", "深圳", "杭州", "成都", "武汉", "南京", "苏州", "西安"];
const STREETS = ["中山路", "解放路", "人民大道", "科技园路", "幸福街", "建设路"];

function pick<T>(arr: T[]): T {
  return arr[Math.floor(Math.random() * arr.length)]!;
}

function digits(n: number): string {
  let s = "";
  for (let i = 0; i < n; i++) s += Math.floor(Math.random() * 10);
  return s;
}

export function fakeName(): string {
  return pick(SURNAMES) + pick(GIVEN) + (Math.random() > 0.5 ? pick(GIVEN) : "");
}

export function fakePhone(): string {
  const prefix = pick(["130", "131", "132", "135", "136", "137", "138", "139", "150", "151", "152", "158", "186", "188", "189"]);
  return prefix + digits(8);
}

export function fakeEmail(name?: string): string {
  const user = (name || fakeName()).replace(/\s/g, "").toLowerCase() + digits(3);
  return `${user}@${pick(["example.com", "mail.test", "dev.local", "toolbox.cn"])}`;
}

export function fakeAddress(): string {
  return `${pick(CITIES)}市${pick(STREETS)}${Math.floor(Math.random() * 200) + 1}号`;
}

export function fakeId(): string {
  return `U${Date.now().toString(36)}${digits(4)}`.toUpperCase();
}

export interface FakeRecord {
  id: string;
  name: string;
  phone: string;
  email: string;
  address: string;
  age: number;
  active: boolean;
}

export function fakeRecord(): FakeRecord {
  const name = fakeName();
  return {
    id: fakeId(),
    name,
    phone: fakePhone(),
    email: fakeEmail(name),
    address: fakeAddress(),
    age: 18 + Math.floor(Math.random() * 40),
    active: Math.random() > 0.3,
  };
}

export function fakeRecords(count: number): FakeRecord[] {
  return Array.from({ length: Math.max(1, Math.min(count, 200)) }, fakeRecord);
}

const LOREM_CN = "在本地完成开发与日常小工具处理，无需上传数据。码工箱提供格式化、编码、转换与辅助能力，帮助你更快完成手头工作。";
const LOREM_EN = "Lorem ipsum dolor sit amet, consectetur adipiscing elit. Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua. ";

export function lorem(paragraphs: number, lang: "zh" | "en"): string {
  const n = Math.max(1, Math.min(paragraphs, 20));
  if (lang === "zh") return Array.from({ length: n }, () => LOREM_CN).join("\n\n");
  return Array.from({ length: n }, () => LOREM_EN.repeat(3).trim()).join("\n\n");
}
