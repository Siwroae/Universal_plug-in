export async function canvasToPngBuffer(canvas: HTMLCanvasElement): Promise<ArrayBuffer> {
  const blob = await new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("导出 PNG 失败"))), "image/png");
  });
  return blob.arrayBuffer();
}

export function drawSquareIcon(img: HTMLImageElement, size: number): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d")!;
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  const side = Math.min(img.width, img.height);
  const sx = (img.width - side) / 2;
  const sy = (img.height - side) / 2;
  ctx.clearRect(0, 0, size, size);
  ctx.drawImage(img, sx, sy, side, side, 0, 0, size, size);
  return canvas;
}

export async function pngsToIco(images: { size: number; png: ArrayBuffer }[]): Promise<Blob> {
  const list = [...images].sort((a, b) => a.size - b.size);
  const count = list.length;
  const headerSize = 6 + 16 * count;
  let offset = headerSize;
  const header = new Uint8Array(6);
  const hv = new DataView(header.buffer);
  hv.setUint16(0, 0, true);
  hv.setUint16(2, 1, true);
  hv.setUint16(4, count, true);

  const entries: Uint8Array[] = [];
  const payloads: Uint8Array[] = [];
  for (const img of list) {
    const data = new Uint8Array(img.png);
    payloads.push(data);
    const dim = img.size >= 256 ? 0 : img.size;
    const entry = new Uint8Array(16);
    const v = new DataView(entry.buffer);
    entry[0] = dim;
    entry[1] = dim;
    v.setUint16(4, 1, true);
    v.setUint16(6, 32, true);
    v.setUint32(8, data.length, true);
    v.setUint32(12, offset, true);
    offset += data.length;
    entries.push(entry);
  }

  const out = new Uint8Array(offset);
  out.set(header, 0);
  entries.forEach((e, i) => out.set(e, 6 + i * 16));
  let pos = headerSize;
  for (const p of payloads) {
    out.set(p, pos);
    pos += p.length;
  }
  return new Blob([out], { type: "image/x-icon" });
}
