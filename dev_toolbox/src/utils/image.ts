export { downloadBlob } from "@/utils/clipboard";
export function loadImageFile(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("图片加载失败"));
    };
    img.src = url;
  });
}

export function canvasToBlob(canvas: HTMLCanvasElement, type: string, quality?: number): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("导出失败"))),
      type,
      quality,
    );
  });
}

export function rgbToHex(r: number, g: number, b: number): string {
  return `#${[r, g, b].map((n) => Math.max(0, Math.min(255, n)).toString(16).padStart(2, "0")).join("")}`;
}

export interface SampledColor {
  hex: string;
  r: number;
  g: number;
  b: number;
  count: number;
}

export function extractPalette(img: HTMLImageElement, maxColors = 8): SampledColor[] {
  const canvas = document.createElement("canvas");
  const size = 80;
  const scale = Math.min(size / img.width, size / img.height, 1);
  canvas.width = Math.max(1, Math.round(img.width * scale));
  canvas.height = Math.max(1, Math.round(img.height * scale));
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return [];
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  const { data } = ctx.getImageData(0, 0, canvas.width, canvas.height);
  const buckets = new Map<string, SampledColor>();
  for (let i = 0; i < data.length; i += 4) {
    const a = data[i + 3];
    if (a < 128) continue;
    const r = data[i] >> 4 << 4;
    const g = data[i + 1] >> 4 << 4;
    const b = data[i + 2] >> 4 << 4;
    const hex = rgbToHex(r, g, b);
    const cur = buckets.get(hex);
    if (cur) cur.count += 1;
    else buckets.set(hex, { hex, r, g, b, count: 1 });
  }
  return Array.from(buckets.values())
    .sort((a, b) => b.count - a.count)
    .slice(0, maxColors);
}
