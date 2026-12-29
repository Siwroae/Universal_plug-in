<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from "vue";
import { NButton, NEmpty, NProgress, NSelect, NSlider, useMessage } from "naive-ui";
import { canvasToBlob, loadImageFile } from "@/utils/image";
import { downloadBlob, downloadBlobs, downloadWithToast } from "@/utils/clipboard";
import { fileKey, mergeImageFiles } from "@/utils/imageFiles";
import FileDropzone from "@/components/FileDropzone.vue";

type Item = { key: string; name: string; before: number; after: number; url: string; blob: Blob; error?: string };
type OutType = "image/png" | "image/jpeg" | "image/webp";

const IMAGE_ACCEPT = "image/png,image/jpeg,image/webp,image/gif,image/bmp,.png,.jpg,.jpeg,.webp,.gif,.bmp";
const format = ref<OutType>("image/png");
const quality = ref(0.92);
const files = ref<File[]>([]);
const list = ref<Item[]>([]);
const busy = ref(false);
const progress = ref(0);
const progressText = ref("");
const message = useMessage();
const options = [
  { label: "PNG", value: "image/png" },
  { label: "JPEG", value: "image/jpeg" },
  { label: "WebP", value: "image/webp" },
];

let runId = 0;
let timer = 0;
const ext = computed(() => (format.value === "image/png" ? "png" : format.value === "image/webp" ? "webp" : "jpg"));

function kb(n: number) {
  return n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(2)} MB` : `${(n / 1024).toFixed(1)} KB`;
}

async function convert(selected: File[]) {
  const my = ++runId;
  busy.value = true;
  progress.value = 0;
  const prev = new Map(list.value.map((i) => [i.key, i.url]));
  const out: Item[] = [];
  try {
    for (let i = 0; i < selected.length; i++) {
      if (my !== runId) return;
      const file = selected[i]!;
      progressText.value = `正在转换 ${i + 1} / ${selected.length}：${file.name}`;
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
        const blob = await canvasToBlob(canvas, format.value, format.value === "image/png" ? undefined : quality.value);
        const key = fileKey(file);
        const old = prev.get(key);
        if (old) URL.revokeObjectURL(old);
        prev.delete(key);
        out.push({ key, name: file.name, before: file.size, after: blob.size, url: URL.createObjectURL(blob), blob });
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
    prev.forEach((url) => URL.revokeObjectURL(url));
    list.value = out;
  } finally {
    if (my === runId) {
      busy.value = false;
      progressText.value = "";
    }
  }
}

async function onAdd(incoming: File[]) {
  const before = files.value.length;
  const merged = mergeImageFiles(files.value, incoming);
  files.value = merged.files;
  if (merged.skipped) message.warning(`已跳过 ${merged.skipped} 个非图片文件`);
  if (merged.truncated) message.warning("单次最多处理 200 张");
  if (files.value.length > before) await convert(files.value);
}

function clearAll() {
  list.value.forEach((i) => i.url && URL.revokeObjectURL(i.url));
  list.value = [];
  files.value = [];
}

watch([format, quality], () => {
  window.clearTimeout(timer);
  timer = window.setTimeout(() => {
    if (files.value.length) void convert(files.value);
  }, 180);
});

onUnmounted(() => {
  runId += 1;
  window.clearTimeout(timer);
  list.value.forEach((i) => i.url && URL.revokeObjectURL(i.url));
});

async function downloadOne(item: Item) {
  if (item.error) return;
  const base = item.name.replace(/\.[^.]+$/, "");
  await downloadWithToast(message, () => downloadBlob(`${base}.${ext.value}`, item.blob));
}

async function downloadAll() {
  const payload = list.value.filter((i) => !i.error).map((item) => ({
    filename: `${item.name.replace(/\.[^.]+$/, "")}.${ext.value}`,
    blob: item.blob,
  }));
  await downloadWithToast(message, () => downloadBlobs(payload, { subdir: "converted" }), { openFolder: true });
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <FileDropzone compact :accept="IMAGE_ACCEPT" multiple hint="添加图片（可多选）" @files="onAdd" />
      <NSelect v-model:value="format" :options="options" style="width:120px" :disabled="busy" />
      <div v-if="format !== 'image/png'" class="q">
        <span class="hint">质量 {{ Math.round(quality * 100) }}%</span>
        <NSlider v-model:value="quality" :min="0.1" :max="1" :step="0.01" style="width:140px" :disabled="busy" />
      </div>
      <NButton :disabled="!list.length || busy" @click="clearAll">清空</NButton>
      <NButton type="primary" :disabled="!list.some((i) => !i.error) || busy" @click="downloadAll">全部下载</NButton>
    </div>
    <p class="hint">可追加多张，再选不会覆盖已有列表。输出 JPEG 时透明区域会铺白底。</p>
    <div v-if="busy" class="progress">
      <NProgress type="line" :percentage="progress" :show-indicator="false" />
      <span class="hint">{{ progressText }}</span>
    </div>
    <div v-if="!list.length" class="empty panel"><NEmpty description="选择或拖入多张图片开始转换" /></div>
    <div v-else class="list">
      <div v-for="item in list" :key="item.key" class="panel panel-pad row">
        <img v-if="item.url" :src="item.url" alt="" />
        <div v-else class="ph" />
        <div>
          <strong>{{ item.name }}</strong>
          <p v-if="item.error" class="hint err">{{ item.error }}</p>
          <p v-else class="hint">{{ kb(item.before) }} → {{ kb(item.after) }}</p>
        </div>
        <NButton size="small" :disabled="!!item.error || busy" @click="downloadOne(item)">下载</NButton>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; }
.toolbar, .q { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.progress { display: flex; flex-direction: column; gap: 6px; }
.list { display: flex; flex-direction: column; gap: 10px; }
.row { display: grid; grid-template-columns: 72px 1fr auto; gap: 12px; align-items: center; }
.row img, .ph { width: 72px; height: 72px; object-fit: cover; border-radius: 10px; border: 1px solid var(--line); }
.ph { background: #eee; }
.row p { margin: 4px 0 0; }
.err { color: #d03050; }
.empty { padding: 28px; }
</style>
