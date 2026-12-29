const IMAGE_EXT = /\.(png|jpe?g|webp|gif|bmp|ico|tiff?|avif)$/i;
const MAX_BATCH = 200;

export function isImageFile(file: File): boolean {
  if (file.type.startsWith("image/") && file.type !== "image/svg+xml") return true;
  return IMAGE_EXT.test(file.name);
}

export function fileKey(file: File): string {
  return `${file.name}:${file.size}:${file.lastModified}`;
}

export function mergeImageFiles(current: File[], incoming: File[]): { files: File[]; skipped: number; truncated: boolean } {
  const map = new Map<string, File>();
  for (const f of current) map.set(fileKey(f), f);
  let skipped = 0;
  for (const f of incoming) {
    if (!isImageFile(f)) {
      skipped += 1;
      continue;
    }
    map.set(fileKey(f), f);
  }
  let files = Array.from(map.values());
  const truncated = files.length > MAX_BATCH;
  if (truncated) files = files.slice(0, MAX_BATCH);
  return { files, skipped, truncated };
}

type EntryLike = {
  isFile: boolean;
  isDirectory: boolean;
  file: (ok: (f: File) => void, err?: (e: Error) => void) => void;
  createReader: () => { readEntries: (ok: (entries: EntryLike[]) => void, err?: (e: Error) => void) => void };
};

async function walkEntry(entry: EntryLike, out: File[]): Promise<void> {
  if (entry.isFile) {
    const file = await new Promise<File>((resolve, reject) => entry.file(resolve, reject));
    out.push(file);
    return;
  }
  if (!entry.isDirectory) return;
  const reader = entry.createReader();
  const readAll = async (): Promise<void> => {
    const batch = await new Promise<EntryLike[]>((resolve, reject) => reader.readEntries(resolve, reject));
    if (!batch.length) return;
    for (const child of batch) await walkEntry(child, out);
    await readAll();
  };
  await readAll();
}

/** 拖入文件或文件夹时收集全部条目。 */
export async function filesFromDataTransfer(dt: DataTransfer | null): Promise<File[]> {
  if (!dt) return [];
  const items = dt.items;
  if (items?.length) {
    const out: File[] = [];
    const tasks: Promise<void>[] = [];
    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      const entry = (item as DataTransferItem & { webkitGetAsEntry?: () => FileSystemEntry | null }).webkitGetAsEntry?.();
      if (entry) tasks.push(walkEntry(entry as unknown as EntryLike, out));
      else {
        const file = item.getAsFile();
        if (file) out.push(file);
      }
    }
    if (tasks.length) {
      await Promise.all(tasks);
      return out;
    }
  }
  return Array.from(dt.files || []);
}

export function filesFromBase64List(
  list: { filename?: string; name?: string; mime?: string; dataBase64?: string }[],
): File[] {
  const out: File[] = [];
  for (const item of list) {
    const name = item.filename || item.name;
    const b64 = item.dataBase64;
    if (!name || !b64) continue;
    const binary = atob(b64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    out.push(new File([bytes], name, { type: item.mime || "application/octet-stream" }));
  }
  return out;
}
