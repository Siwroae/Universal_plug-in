<script setup lang="ts">
import { ref } from "vue";
import { NButton, NSlider, useMessage } from "naive-ui";
import { canvasToBlob, loadImageFile } from "@/utils/image";
import { downloadBlob, downloadWithToast } from "@/utils/clipboard";

const opacity = ref(0.6);
const preview = ref("");
const message = useMessage();
let base: HTMLImageElement | null = null;
let overlay: HTMLImageElement | null = null;

async function onBase(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0];
  if (!f) return;
  try {
    base = await loadImageFile(f);
    await render();
  } catch (err) {
    message.error(err instanceof Error ? err.message : String(err));
  }
}
async function onOverlay(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0];
  if (!f) return;
  try {
    overlay = await loadImageFile(f);
    await render();
  } catch (err) {
    message.error(err instanceof Error ? err.message : String(err));
  }
}

async function render() {
  if (!base) return;
  const canvas = document.createElement("canvas");
  canvas.width = base.width;
  canvas.height = base.height;
  const ctx = canvas.getContext("2d")!;
  ctx.drawImage(base, 0, 0);
  if (overlay) {
    ctx.globalAlpha = opacity.value;
    const scale = Math.min(base.width / overlay.width, base.height / overlay.height);
    const w = overlay.width * scale;
    const h = overlay.height * scale;
    ctx.drawImage(overlay, (base.width - w) / 2, (base.height - h) / 2, w, h);
    ctx.globalAlpha = 1;
  }
  const blob = await canvasToBlob(canvas, "image/png");
  if (preview.value) URL.revokeObjectURL(preview.value);
  preview.value = URL.createObjectURL(blob);
}

async function download() {
  if (!preview.value) return;
  const blob = await (await fetch(preview.value)).blob();
  await downloadWithToast(message, () => downloadBlob("overlay.png", blob));
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <label class="hint">底图 <input type="file" accept="image/*" @change="onBase" /></label>
      <label class="hint">前景 <input type="file" accept="image/*" @change="onOverlay" /></label>
      <span class="hint">透明度 {{ Math.round(opacity * 100) }}%</span>
      <NSlider v-model:value="opacity" :min="0" :max="1" :step="0.01" style="width:160px" @update:value="render" />
      <NButton type="primary" :disabled="!preview" @click="download">下载 PNG</NButton>
    </div>
    <img v-if="preview" :src="preview" class="preview panel" alt="overlay" />
  </div>
</template>

<style scoped>
.preview { max-width: 100%; border-radius: 14px; border: 1px solid var(--line); }
</style>
