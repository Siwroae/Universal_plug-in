<script setup lang="ts">
import { ref } from "vue";
import { NButton, useMessage } from "naive-ui";
import { extractPalette, loadImageFile, rgbToHex } from "@/utils/image";
import { copyText } from "@/utils/clipboard";

const preview = ref("");
const picked = ref("#e8a317");
const palette = ref<{ hex: string; count: number }[]>([]);
const canvasRef = ref<HTMLCanvasElement | null>(null);
const message = useMessage();

async function onFile(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0];
  if (!file) return;
  const img = await loadImageFile(file);
  preview.value = file.name;
  const canvas = canvasRef.value!;
  const max = 640;
  const scale = Math.min(max / img.width, max / img.height, 1);
  canvas.width = Math.round(img.width * scale);
  canvas.height = Math.round(img.height * scale);
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  palette.value = extractPalette(img, 10).map((c) => ({ hex: c.hex, count: c.count }));
  picked.value = palette.value[0]?.hex || "#000000";
}

function onClick(e: MouseEvent) {
  const canvas = canvasRef.value;
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  const x = Math.floor(((e.clientX - rect.left) / rect.width) * canvas.width);
  const y = Math.floor(((e.clientY - rect.top) / rect.height) * canvas.height);
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return;
  const [r, g, b] = ctx.getImageData(x, y, 1, 1).data;
  picked.value = rgbToHex(r, g, b);
}

async function copy(hex: string) {
  const ok = await copyText(hex);
  message[ok ? "success" : "error"](ok ? `已复制 ${hex}` : "复制失败");
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <input type="file" accept="image/*" @change="onFile" />
      <span class="hint">{{ preview || "上传图片后点击画面取色，或使用下方主色" }}</span>
    </div>
    <div class="layout">
      <canvas ref="canvasRef" class="canvas" @click="onClick" />
      <div class="panel panel-pad side">
        <div class="swatch" :style="{ background: picked }" />
        <p class="mono" @click="copy(picked)">{{ picked }}</p>
        <NButton @click="copy(picked)">复制当前色</NButton>
        <div class="palette">
          <button
            v-for="c in palette"
            :key="c.hex"
            type="button"
            class="p"
            :style="{ background: c.hex }"
            :title="c.hex"
            @click="picked = c.hex; copy(c.hex)"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.layout { display: grid; grid-template-columns: 1fr 220px; gap: 14px; }
.canvas {
  width: 100%;
  max-height: 480px;
  border-radius: 14px;
  border: 1px solid var(--line);
  background: #fff;
  cursor: crosshair;
}
.side { display: flex; flex-direction: column; gap: 10px; }
.swatch { height: 100px; border-radius: 12px; border: 1px solid var(--line); }
.mono { cursor: pointer; margin: 0; }
.palette { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; }
.p { aspect-ratio: 1; border: 0; border-radius: 8px; cursor: pointer; border: 1px solid rgba(0,0,0,.06); }
@media (max-width: 800px) { .layout { grid-template-columns: 1fr; } }
</style>
