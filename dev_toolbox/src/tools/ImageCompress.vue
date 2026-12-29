<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { NButton, NEmpty, NProgress, NSelect, NSlider, useMessage } from "naive-ui";
import { canvasToBlob, loadImageFile } from "@/utils/image";
import { downloadBlob, downloadBlobs, downloadWithToast } from "@/utils/clipboard";
import { filesFromBase64List, filesFromDataTransfer, fileKey, mergeImageFiles } from "@/utils/imageFiles";
import FileDropzone from "@/components/FileDropzone.vue";

type Item = { key: string; name: string; before: number; after: number; url: string; blob: Blob; error?: string };

const IMAGE_ACCEPT = "image/png,image/jpeg,image/webp,image/gif,image/bmp,.png,.jpg,.jpeg,.webp,.gif,.bmp,.ico,.tif,.tiff";

const quality = ref(0.75);
const format = ref<"image/jpeg" | "image/webp">("image/jpeg");
const list = ref<Item[]>([]);
const files = ref<File[]>([]);
const busy = ref(false);
const progress = ref(0);
const progressText = ref("");
const desktop = ref(false);
const folderInput = ref<HTMLInputElement | null>(null);
const message = useMessage();
const options = [
  { label: "JPEG", value: "image/jpeg" },
  { label: "WebP", value: "image/webp" },
];

let runId = 0;
let recompressTimer = 0;

const ext = computed(() => (format.value === "image/webp" ? "webp" : "jpg"));
const totalBefore = computed(() => list.value.reduce((s, i) => s + i.before, 0));
const totalAfter = computed(() => list.value.reduce((s, i) => s + i.after, 0));

function kb(n: number) {
  if (n >= 1024 * 1024) return `${(n / 1024 / 1024).toFixed(2)} MB`;
  return `${(n / 1024).toFixed(1)} KB`;
}

function applyIncoming(incoming: File[]) {
  const { files: next, skipped, truncated } = mergeImageFiles(files.value, incoming);
  const added = next.length - files.value.length;
  files.value = next;
  if (!incoming.length) {
    message.warning("没有选到图片");
    return;
  }
  if (skipped) message.warning(`已跳过 ${skipped} 个非图片文件`);
  if (truncated) message.warning("单次最多处理 200 张，已截取前 200 张");
  if (!added && incoming.length) message.info("这些图片已在列表中");
}

async function compress(selected: File[]) {
  const my = ++runId;
  busy.value = true;
  progress.value = 0;
  progressText.value = `准备压缩 ${selected.length} 张…`;
  const prevUrls = new Map(list.value.map((i) => [i.key, i.url]));
  const out: Item[] = [];
  try {
    for (let i = 0; i < selected.length; i++) {
      if (my !== runId) return;
      const file = selected[i]!;
      progressText.value = `正在压缩 ${i + 1} / ${selected.length}：${file.name}`;
      try {
        const img = await loadImageFile(file);
        const canvas = document.createElement("canvas");
        canvas.width = img.width;
        canvas.height = img.height;
        const ctx = canvas.getContext("2d");
        if (!ctx) throw new Error("无法创建画布");
        if (format.value === "image/jpeg") {
          ctx.fillStyle = "#ffffff";
          ctx.fillRect(0, 0, canvas.width, canvas.height);
        }
        ctx.drawImage(img, 0, 0);
        const blob = await canvasToBlob(canvas, format.value, quality.value);
        const key = fileKey(file);
        const oldUrl = prevUrls.get(key);
        if (oldUrl) URL.revokeObjectURL(oldUrl);
        prevUrls.delete(key);
        out.push({
          key,
          name: file.name,
          before: file.size,
          after: blob.size,
          url: URL.createObjectURL(blob),
          blob,
        });
      } catch (e) {
        out.push({
          key: fileKey(file),
          name: file.name,
          before: file.size,
          after: file.size,
          url: "",
          blob: file,
          error: e instanceof Error ? e.message : String(e),
        });
      }
      progress.value = Math.round(((i + 1) / selected.length) * 100);
    }
    if (my !== runId) return;
    prevUrls.forEach((url) => URL.revokeObjectURL(url));
    list.value = out;
    const failed = out.filter((i) => i.error).length;
    if (failed) message.warning(`${out.length - failed} 张成功，${failed} 张失败`);
    else if (out.length) message.success(`已压缩 ${out.length} 张`);
  } finally {
    if (my === runId) {
      busy.value = false;
      progressText.value = "";
    }
  }
}

async function onAddFiles(incoming: File[]) {
  const before = files.value.length;
  applyIncoming(incoming);
  if (files.value.length > before) await compress(files.value);
}

async function pickNative(folder: boolean) {
  const api = window.pywebview?.api;
  if (!api) return;
  busy.value = true;
  progressText.value = folder ? "选择文件夹…" : "选择图片…";
  try {
    const res = folder ? await api.pick_image_folder?.() : await api.pick_images?.();
    if (!res?.ok) {
      if (res?.error) message.error(res.error);
      return;
    }
    if (res.cancelled) return;
    if (res.skipped) message.warning(`已跳过 ${res.skipped} 个文件`);
    const incoming = filesFromBase64List(res.files || []);
    await onAddFiles(incoming);
  } catch (e) {
    message.error(e instanceof Error ? e.message : String(e));
  } finally {
    busy.value = false;
    progressText.value = "";
  }
}

function onFolderChange(e: Event) {
  const picked = Array.from((e.target as HTMLInputElement).files || []);
  (e.target as HTMLInputElement).value = "";
  void onAddFiles(picked);
}

async function onDrop(e: DragEvent) {
  e.preventDefault();
  const incoming = await filesFromDataTransfer(e.dataTransfer);
  await onAddFiles(incoming);
}

function addFolder() {
  if (desktop.value) void pickNative(true);
  else folderInput.value?.click();
}

function removeAt(index: number) {
  const item = list.value[index];
  if (item?.url) URL.revokeObjectURL(item.url);
  const key = item?.key || files.value[index] && fileKey(files.value[index]!);
  list.value = list.value.filter((_, i) => i !== index);
  files.value = files.value.filter((f) => fileKey(f) !== key);
}

function clearAll() {
  list.value.forEach((i) => i.url && URL.revokeObjectURL(i.url));
  list.value = [];
  files.value = [];
  progress.value = 0;
}

watch([quality, format], () => {
  window.clearTimeout(recompressTimer);
  recompressTimer = window.setTimeout(() => {
    if (files.value.length) void compress(files.value);
  }, 180);
});

onMounted(() => {
  const sync = () => {
    desktop.value = typeof window.pywebview?.api?.pick_images === "function";
  };
  sync();
  window.addEventListener("pywebviewready", sync);
});

onUnmounted(() => {
  runId += 1;
  window.clearTimeout(recompressTimer);
  list.value.forEach((i) => i.url && URL.revokeObjectURL(i.url));
});

async function downloadOne(item: Item) {
  if (item.error) return;
  const base = item.name.replace(/\.[^.]+$/, "");
  await downloadWithToast(message, () => downloadBlob(`${base}.min.${ext.value}`, item.blob));
}

async function downloadAll() {
  const okItems = list.value.filter((i) => !i.error);
  const payload = okItems.map((item, i) => {
    const base = item.name.replace(/\.[^.]+$/, "") || `image-${i + 1}`;
    return { filename: `${base}.min.${ext.value}`, blob: item.blob };
  });
  await downloadWithToast(message, () => downloadBlobs(payload, { subdir: "compressed" }), { openFolder: true });
}
</script>

<template>
  <div class="compress-page">
    <div class="toolbar">
      <FileDropzone
        compact
        :accept="IMAGE_ACCEPT"
        multiple
        hint="添加图片（可多选）"
        @files="onAddFiles"
      />
      <NButton v-if="desktop" :disabled="busy" @click="pickNative(false)">选择多张图片</NButton>
      <NButton :disabled="busy" @click="addFolder">添加文件夹</NButton>
      <input
        ref="folderInput"
        type="file"
        :accept="IMAGE_ACCEPT"
        webkitdirectory
        multiple
        hidden
        @change="onFolderChange"
      />
      <NSelect v-model:value="format" :options="options" style="width:120px" :disabled="busy" />
      <span class="hint">质量 {{ Math.round(quality * 100) }}%</span>
      <NSlider v-model:value="quality" :min="0.1" :max="1" :step="0.01" style="width:140px" :disabled="busy" />
      <NButton :disabled="!list.length || busy" @click="clearAll">清空</NButton>
      <NButton type="primary" :disabled="!list.some((i) => !i.error) || busy" @click="downloadAll">全部下载</NButton>
    </div>
    <p class="hint">
      支持一次选择多张、追加上传、拖入文件或文件夹。PNG 透明图建议输出 WebP。
      <span v-if="list.length">当前 {{ list.length }} 张，合计 {{ kb(totalBefore) }} → {{ kb(totalAfter) }}</span>
    </p>
    <div v-if="busy" class="progress-wrap">
      <NProgress type="line" :percentage="progress" :show-indicator="false" />
      <span class="hint">{{ progressText }}</span>
    </div>
    <div class="drop" @dragover.prevent @drop="onDrop">
      <div v-if="!list.length" class="empty">
        <NEmpty description="选择、追加或拖入多张图片开始批量压缩" />
      </div>
      <div v-else class="list">
        <div v-for="(item, index) in list" :key="item.key" class="panel panel-pad row">
          <img v-if="item.url" :src="item.url" alt="" />
          <div v-else class="ph" />
          <div>
            <strong>{{ item.name }}</strong>
            <p v-if="item.error" class="hint err">{{ item.error }}</p>
            <p v-else class="hint">
              {{ kb(item.before) }} → {{ kb(item.after) }}
              （{{ item.after < item.before ? `减小 ${Math.round((1 - item.after / item.before) * 100)}%` : "未缩小" }}）
            </p>
          </div>
          <div class="actions">
            <NButton size="small" :disabled="!!item.error || busy" @click="downloadOne(item)">下载</NButton>
            <NButton size="small" quaternary :disabled="busy" @click="removeAt(index)">移除</NButton>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.compress-page { display: flex; flex-direction: column; gap: 12px; }
.toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.progress-wrap { display: flex; flex-direction: column; gap: 6px; }
.drop {
  min-height: 200px;
  border: 1px dashed var(--line);
  border-radius: 12px;
  padding: 12px;
  background: rgba(255,255,255,.5);
}
.list { display: flex; flex-direction: column; gap: 10px; }
.row { display: grid; grid-template-columns: 72px 1fr auto; gap: 12px; align-items: center; }
.row img, .ph { width: 72px; height: 72px; object-fit: cover; border-radius: 10px; border: 1px solid var(--line); }
.ph { background: #eee; }
.row p { margin: 4px 0 0; }
.err { color: #d03050; }
.actions { display: flex; gap: 6px; }
.empty { padding: 36px; }
</style>
