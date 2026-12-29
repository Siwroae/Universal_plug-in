<script setup lang="ts">
import { computed, ref } from "vue";
import { useRouter } from "vue-router";
import {
  NButton,
  NCheckbox,
  NColorPicker,
  NInputNumber,
  NSelect,
  NTabPane,
  NTabs,
  useMessage,
} from "naive-ui";
import { copyText, downloadBlobs, downloadText, openDownloadsFolder } from "@/utils/clipboard";
import { loadImageFile } from "@/utils/image";
import { canvasToPngBuffer, drawSquareIcon, pngsToIco } from "@/utils/ico";

const SIZES = [16, 32, 48, 64, 128, 256] as const;
const tab = ref("ico");
const router = useRouter();
const message = useMessage();
const fileInput = ref<HTMLInputElement | null>(null);

const fileName = ref("");
const fileSize = ref(0);
const source = ref<HTMLImageElement | null>(null);
const previewUrl = ref("");
const selected = ref<number[]>([...SIZES]);
const busy = ref(false);

const allChecked = computed({
  get: () => selected.value.length === SIZES.length,
  set: (v: boolean) => {
    selected.value = v ? [...SIZES] : [];
  },
});

function toggleSize(size: number, on: boolean) {
  if (on && !selected.value.includes(size)) selected.value = [...selected.value, size].sort((a, b) => a - b);
  if (!on) selected.value = selected.value.filter((s) => s !== size);
}

function kb(n: number) {
  return n >= 1024 ? `${(n / 1024).toFixed(2)} KB` : `${n} B`;
}

async function onFile(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0];
  if (!file) return;
  try {
    const img = await loadImageFile(file);
    source.value = img;
    fileName.value = file.name;
    fileSize.value = file.size;
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);
    previewUrl.value = URL.createObjectURL(file);
  } catch (err) {
    message.error(err instanceof Error ? err.message : "图片加载失败");
  }
}

function clearAll() {
  source.value = null;
  fileName.value = "";
  fileSize.value = 0;
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);
  previewUrl.value = "";
  selected.value = [...SIZES];
  if (fileInput.value) fileInput.value.value = "";
}

async function buildPngs(sizes: number[]) {
  if (!source.value) throw new Error("请先上传图片");
  if (!sizes.length) throw new Error("请至少选择一个尺寸");
  const out: { size: number; png: ArrayBuffer; canvas: HTMLCanvasElement }[] = [];
  for (const size of sizes) {
    const canvas = drawSquareIcon(source.value, size);
    out.push({ size, canvas, png: await canvasToPngBuffer(canvas) });
  }
  return out;
}

async function downloadSelected() {
  await exportIcons(selected.value, false);
}

async function downloadAll() {
  await exportIcons([...SIZES], true);
}

async function exportIcons(sizes: number[], asIco: boolean) {
  busy.value = true;
  try {
    const built = await buildPngs(sizes);
    const base = (fileName.value.replace(/\.[^.]+$/, "") || "icon").slice(0, 40);
    const files: { filename: string; blob: Blob }[] = [];

    if (asIco) {
      const ico = await pngsToIco(built.map(({ size, png }) => ({ size, png })));
      files.push({ filename: `${base}.ico`, blob: ico });
    }
    for (const item of built) {
      files.push({
        filename: `${base}_${item.size}x${item.size}.png`,
        blob: new Blob([item.png], { type: "image/png" }),
      });
    }

    const res = await downloadBlobs(files, { subdir: `${base}_icons` });
    if (!res.ok) throw new Error(res.error || "保存失败");

    const tip = res.folder
      ? `已保存 ${files.length} 个文件到：${res.folder}`
      : `已触发 ${files.length} 个文件下载`;
    message.success(tip);
    if (res.folder) await openDownloadsFolder(res.folder);
  } catch (err) {
    message.error(err instanceof Error ? err.message : String(err));
  } finally {
    busy.value = false;
  }
}

const shape = ref("star");
const color = ref("#e8a317");
const size = ref(128);
const shapes = [
  { label: "星形", value: "star" },
  { label: "心形", value: "heart" },
  { label: "圆形", value: "circle" },
  { label: "方块", value: "square" },
  { label: "三角", value: "triangle" },
  { label: "对勾", value: "check" },
];

const svg = computed(() => {
  const s = size.value;
  const c = color.value;
  if (shape.value === "circle") {
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${s}" height="${s}" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" fill="${c}"/></svg>`;
  }
  if (shape.value === "square") {
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${s}" height="${s}" viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="16" rx="3" fill="${c}"/></svg>`;
  }
  if (shape.value === "triangle") {
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${s}" height="${s}" viewBox="0 0 24 24"><path fill="${c}" d="M12 4l10 16H2z"/></svg>`;
  }
  if (shape.value === "heart") {
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${s}" height="${s}" viewBox="0 0 24 24"><path fill="${c}" d="M12 21s-7.2-4.6-9.5-8.2C.4 9.5 2.2 5.5 6 5.5c2 0 3.4 1.1 4 2.2.6-1.1 2-2.2 4-2.2 3.8 0 5.6 4 3.5 7.3C19.2 16.4 12 21 12 21z"/></svg>`;
  }
  if (shape.value === "check") {
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${s}" height="${s}" viewBox="0 0 24 24"><path fill="none" stroke="${c}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg>`;
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${s}" height="${s}" viewBox="0 0 24 24"><path fill="${c}" d="M12 2l2.9 6.6L22 9.3l-5 4.9 1.2 7L12 17.8 5.8 21.2 7 14.2 2 9.3l7.1-.7z"/></svg>`;
});
const dataUrl = computed(() => `data:image/svg+xml;utf8,${encodeURIComponent(svg.value)}`);

async function copySvg() {
  const ok = await copyText(svg.value);
  message[ok ? "success" : "error"](ok ? "已复制 SVG" : "复制失败");
}
</script>

<template>
  <div class="page">
    <NTabs v-model:value="tab" type="segment">
      <NTabPane name="ico" tab="ICO 图标制作">
        <div class="ico-layout">
          <div class="panel panel-pad left">
            <h3>上传图片</h3>
            <p class="hint">选择图片文件以生成 ICO 图标</p>
            <div class="drop">
              <input
                ref="fileInput"
                type="file"
                accept="image/png,image/jpeg,image/gif,image/webp,image/svg+xml"
                hidden
                @change="onFile"
              />
              <NButton type="primary" @click="fileInput?.click()">选择图片</NButton>
              <img v-if="previewUrl" :src="previewUrl" class="thumb" alt="预览" />
            </div>
            <p v-if="fileName" class="meta">
              文件名：{{ fileName }}<br />
              文件大小：{{ kb(fileSize) }}
            </p>
            <h3>操作</h3>
            <NButton block :disabled="!source" @click="clearAll">清空</NButton>
            <div class="tips">
              <strong>使用说明</strong>
              <ul>
                <li>上传图片后，可生成 16～256 多种尺寸</li>
                <li>勾选需要的尺寸，再点「下载选中尺寸」</li>
                <li>也可一键下载全部尺寸的 PNG，以及合并的 .ico</li>
                <li>文件会保存到系统「下载」目录下的子文件夹，并自动打开</li>
                <li>建议上传正方形图片；支持 PNG、JPG、GIF、WebP</li>
              </ul>
            </div>
          </div>

          <div class="right">
            <div class="size-head">
              <h3>图标尺寸选择</h3>
              <NCheckbox v-model:checked="allChecked">全选</NCheckbox>
            </div>
            <div class="size-grid">
              <label v-for="s in SIZES" :key="s" class="size-card">
                <strong>{{ s }}×{{ s }} 图标</strong>
                <NCheckbox
                  :checked="selected.includes(s)"
                  @update:checked="(v) => toggleSize(s, v)"
                >
                  选择此尺寸
                </NCheckbox>
              </label>
            </div>
            <div class="actions">
              <NButton type="primary" :loading="busy" :disabled="!source" @click="downloadSelected">
                下载选中尺寸
              </NButton>
              <NButton type="primary" :loading="busy" :disabled="!source" @click="downloadAll">
                一键下载全部
              </NButton>
            </div>
            <NButton text type="primary" @click="router.push('/tool/ui-spec')">查看 UI 尺寸规范</NButton>
          </div>
        </div>
      </NTabPane>

      <NTabPane name="svg" tab="SVG 图形">
        <div class="toolbar">
          <NSelect v-model:value="shape" :options="shapes" style="width:130px" />
          <NColorPicker v-model:value="color" :show-alpha="false" style="width:120px" />
          <label class="hint">尺寸 <NInputNumber v-model:value="size" :min="32" :max="512" :step="8" style="width:110px" /></label>
          <NButton type="primary" @click="copySvg">复制 SVG</NButton>
          <NButton @click="downloadText(`icon-${shape}.svg`, svg, 'image/svg+xml')">下载 SVG</NButton>
        </div>
        <div class="editor-grid">
          <div class="panel panel-pad stage">
            <img :src="dataUrl" alt="icon" />
          </div>
          <textarea class="box" :value="svg" readonly />
        </div>
      </NTabPane>
    </NTabs>
  </div>
</template>

<style scoped>
.ico-layout {
  display: grid;
  grid-template-columns: minmax(280px, 0.95fr) minmax(0, 1.15fr);
  gap: 16px;
  padding-top: 12px;
}
.left h3, .right h3 { margin: 0 0 8px; font-size: 15px; }
.drop {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 22px 16px;
  border: 1px dashed var(--line);
  border-radius: 12px;
  background: #fff;
  margin: 8px 0 12px;
}
.thumb {
  width: 88px;
  height: 88px;
  object-fit: cover;
  border-radius: 12px;
  border: 1px solid var(--line);
}
.meta { font-size: 13px; color: var(--muted); line-height: 1.7; }
.tips {
  margin-top: 16px;
  padding: 12px 14px;
  border-left: 3px solid #0f766e;
  background: #f0fdfa;
  border-radius: 0 10px 10px 0;
  font-size: 13px;
  color: #334155;
}
.tips ul { margin: 8px 0 0; padding-left: 18px; line-height: 1.7; }
.size-head { display: flex; justify-content: space-between; align-items: center; }
.size-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin: 10px 0 16px;
}
.size-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fff;
  cursor: pointer;
}
.size-card strong { color: #0f766e; }
.actions { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 8px; }
.stage { min-height: 260px; display: grid; place-items: center; background: #fff; }
.stage img { max-width: 70%; }
@media (max-width: 860px) {
  .ico-layout { grid-template-columns: 1fr; }
}
</style>
