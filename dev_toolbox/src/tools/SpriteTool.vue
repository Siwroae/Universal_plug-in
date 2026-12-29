<script setup lang="ts">
import { ref } from "vue";
import { NButton, NInputNumber, useMessage } from "naive-ui";
import { canvasToBlob, loadImageFile } from "@/utils/image";
import { copyWithToast, downloadBlob, downloadWithToast } from "@/utils/clipboard";

interface Item { name: string; img: HTMLImageElement }

const items = ref<Item[]>([]);
const gap = ref(0);
const cssText = ref("");
const previewUrl = ref("");
const message = useMessage();

async function onFiles(e: Event) {
  const files = Array.from((e.target as HTMLInputElement).files || []);
  const loaded: Item[] = [];
  for (const f of files) {
    loaded.push({ name: f.name.replace(/\.[^.]+$/, ""), img: await loadImageFile(f) });
  }
  items.value = loaded;
  await build();
}

async function build() {
  if (!items.value.length) return;
  const h = Math.max(...items.value.map((i) => i.img.height));
  const g = gap.value;
  let x = 0;
  const positions: { name: string; x: number; w: number; h: number }[] = [];
  for (const it of items.value) {
    positions.push({ name: it.name, x, w: it.img.width, h: it.img.height });
    x += it.img.width + g;
  }
  const totalW = Math.max(1, x - g);
  const canvas = document.createElement("canvas");
  canvas.width = totalW;
  canvas.height = h;
  const ctx = canvas.getContext("2d")!;
  for (const [i, it] of items.value.entries()) {
    ctx.drawImage(it.img, positions[i].x, 0);
  }
  const blob = await canvasToBlob(canvas, "image/png");
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);
  previewUrl.value = URL.createObjectURL(blob);
  cssText.value = [
    `.sprite { background-image: url(sprite.png); background-repeat: no-repeat; display: inline-block; }`,
    ...positions.map(
      (p) =>
        `.sprite-${p.name} { width: ${p.w}px; height: ${p.h}px; background-position: -${p.x}px 0; }`,
    ),
  ].join("\n");
}

async function download() {
  if (!previewUrl.value) return;
  const res = await fetch(previewUrl.value);
  const blob = await res.blob();
  await downloadWithToast(message, () => downloadBlob("sprite.png", blob));
}

async function copyCss() {
  await copyWithToast(cssText.value, message, "已复制 CSS");
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <input type="file" accept="image/*" multiple @change="onFiles" />
      <label class="hint">间距 <NInputNumber v-model:value="gap" :min="0" :max="40" style="width:100px" @update:value="build" /></label>
      <NButton type="primary" :disabled="!previewUrl" @click="download">下载 PNG</NButton>
      <NButton :disabled="!cssText" @click="copyCss">复制 CSS</NButton>
    </div>
    <div class="editor-grid">
      <div class="panel panel-pad">
        <img v-if="previewUrl" :src="previewUrl" alt="sprite" class="preview" />
        <p v-else class="hint">选择多张图片横向拼合</p>
      </div>
      <pre class="panel panel-pad mono">{{ cssText || "CSS 将显示在这里" }}</pre>
    </div>
  </div>
</template>

<style scoped>
.preview { max-width: 100%; image-rendering: pixelated; }
pre { margin: 0; white-space: pre-wrap; font-size: 12px; line-height: 1.55; min-height: 200px; }
</style>
