<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from "vue";
import { NButton, NCheckbox, NEmpty, NInputNumber, NProgress, useMessage } from "naive-ui";
import { canvasToBlob, loadImageFile } from "@/utils/image";
import { downloadBlob, downloadBlobs, downloadWithToast } from "@/utils/clipboard";
import { fileKey, mergeImageFiles } from "@/utils/imageFiles";
import FileDropzone from "@/components/FileDropzone.vue";

type Item = { key: string; name: string; w: number; h: number; url: string; blob: Blob; error?: string };

const IMAGE_ACCEPT = "image/png,image/jpeg,image/webp,image/gif,image/bmp,.png,.jpg,.jpeg,.webp,.gif,.bmp";
const width = ref(800);
const height = ref(600);
const keep = ref(true);
const files = ref<File[]>([]);
const list = ref<Item[]>([]);
const busy = ref(false);
const progress = ref(0);
const progressText = ref("");
const message = useMessage();
const sized = ref(false);

let runId = 0;
let timer = 0;
const summary = computed(() => (list.value.length ? `当前 ${list.value.length} 张` : ""));

async function renderAll(selected: File[]) {
  const my = ++runId;
  busy.value = true;
  progress.value = 0;
  const prev = new Map(list.value.map((i) => [i.key, i.url]));
  const out: Item[] = [];
  const targetW = Math.max(1, Math.round(width.value));
  const targetH = Math.max(1, Math.round(height.value));
  try {
    for (let i = 0; i < selected.length; i++) {
      if (my !== runId) return;
      const file = selected[i]!;
      progressText.value = `正在缩放 ${i + 1} / ${selected.length}：${file.name}`;
      try {
        const img = await loadImageFile(file);
        let w = targetW;
        let h = targetH;
        if (keep.value) h = Math.max(1, Math.round(targetW / (img.width / img.height)));
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        if (!ctx) throw new Error("无法创建画布");
        ctx.drawImage(img, 0, 0, w, h);
        const blob = await canvasToBlob(canvas, "image/png");
        const key = fileKey(file);
        const old = prev.get(key);
        if (old) URL.revokeObjectURL(old);
        prev.delete(key);
        out.push({ key, name: file.name, w, h, url: URL.createObjectURL(blob), blob });
      } catch (e) {
        out.push({
          key: fileKey(file),
          name: file.name,
          w: 0,
          h: 0,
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

function schedule() {
  window.clearTimeout(timer);
  timer = window.setTimeout(() => {
    if (files.value.length) void renderAll(files.value);
  }, 180);
}

async function onAdd(incoming: File[]) {
  const before = files.value.length;
  const merged = mergeImageFiles(files.value, incoming);
  files.value = merged.files;
  if (merged.skipped) message.warning(`已跳过 ${merged.skipped} 个非图片文件`);
  if (merged.truncated) message.warning("单次最多处理 200 张");
  if (!sized.value && files.value[0]) {
    const img = await loadImageFile(files.value[0]);
    width.value = img.width;
    height.value = img.height;
    sized.value = true;
  }
  if (files.value.length > before) await renderAll(files.value);
}

function onWidth(v: number | null) {
  width.value = Math.max(1, Number(v || 1));
  schedule();
}
function onHeight(v: number | null) {
  height.value = Math.max(1, Number(v || 1));
  if (keep.value) return;
  schedule();
}

function clearAll() {
  list.value.forEach((i) => i.url && URL.revokeObjectURL(i.url));
  list.value = [];
  files.value = [];
  sized.value = false;
}

watch(keep, () => schedule());

onUnmounted(() => {
  runId += 1;
  window.clearTimeout(timer);
  list.value.forEach((i) => i.url && URL.revokeObjectURL(i.url));
});

async function downloadOne(item: Item) {
  if (item.error) return;
  const base = item.name.replace(/\.[^.]+$/, "");
  await downloadWithToast(message, () => downloadBlob(`${base}_${item.w}x${item.h}.png`, item.blob));
}

async function downloadAll() {
  const payload = list.value.filter((i) => !i.error).map((item) => ({
    filename: `${item.name.replace(/\.[^.]+$/, "")}_${item.w}x${item.h}.png`,
    blob: item.blob,
  }));
  await downloadWithToast(message, () => downloadBlobs(payload, { subdir: "resized" }), { openFolder: true });
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <FileDropzone compact :accept="IMAGE_ACCEPT" multiple hint="添加图片（可多选）" @files="onAdd" />
      <label class="hint">宽 <NInputNumber :value="width" :min="1" :max="8000" style="width:110px" :disabled="busy" @update:value="onWidth" /></label>
      <label v-if="!keep" class="hint">高 <NInputNumber :value="height" :min="1" :max="8000" style="width:110px" :disabled="busy" @update:value="onHeight" /></label>
      <NCheckbox v-model:checked="keep" :disabled="busy">按宽度锁定比例</NCheckbox>
      <NButton :disabled="!list.length || busy" @click="clearAll">清空</NButton>
      <NButton type="primary" :disabled="!list.some((i) => !i.error) || busy" @click="downloadAll">全部下载</NButton>
    </div>
    <p class="hint">锁定比例时每张图按自身宽高比缩放到目标宽度。{{ summary }}</p>
    <div v-if="busy" class="progress">
      <NProgress type="line" :percentage="progress" :show-indicator="false" />
      <span class="hint">{{ progressText }}</span>
    </div>
    <div v-if="!list.length" class="empty panel"><NEmpty description="选择或拖入多张图片开始缩放" /></div>
    <div v-else class="list">
      <div v-for="item in list" :key="item.key" class="panel panel-pad row">
        <img v-if="item.url" :src="item.url" alt="" />
        <div v-else class="ph" />
        <div>
          <strong>{{ item.name }}</strong>
          <p v-if="item.error" class="hint err">{{ item.error }}</p>
          <p v-else class="hint">{{ item.w }} × {{ item.h }}</p>
        </div>
        <NButton size="small" :disabled="!!item.error || busy" @click="downloadOne(item)">下载</NButton>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; }
.toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.progress { display: flex; flex-direction: column; gap: 6px; }
.list { display: flex; flex-direction: column; gap: 10px; }
.row { display: grid; grid-template-columns: 72px 1fr auto; gap: 12px; align-items: center; }
.row img, .ph { width: 72px; height: 72px; object-fit: cover; border-radius: 10px; border: 1px solid var(--line); }
.ph { background: #eee; }
.row p { margin: 4px 0 0; }
.err { color: #d03050; }
.empty { padding: 28px; }
</style>
