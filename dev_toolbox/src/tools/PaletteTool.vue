<script setup lang="ts">
import { computed, ref } from "vue";
import { NColorPicker, NInput, useMessage } from "naive-ui";
import { paletteRows } from "@/data/frontend";
import { hexToRgb, rgbToHex, rgbToHsl } from "@/utils/convert";
import { copyText } from "@/utils/clipboard";

const hex = ref("#e8a317");
const message = useMessage();

const info = computed(() => {
  try {
    const { r, g, b } = hexToRgb(hex.value);
    const hsl = rgbToHsl(r, g, b);
    return { r, g, b, hsl, ok: true as const };
  } catch {
    return { ok: false as const };
  }
});

function setHex(v: string) {
  try {
    const rgb = hexToRgb(v);
    hex.value = rgbToHex(rgb.r, rgb.g, rgb.b);
  } catch { /* keep */ }
}

async function copy(text: string) {
  const ok = await copyText(text);
  message[ok ? "success" : "error"](ok ? `已复制 ${text}` : "复制失败");
}
</script>

<template>
  <div class="page">
    <div class="panel panel-pad picker">
      <div class="preview" :style="{ background: hex }" />
      <div class="fields">
        <NColorPicker :value="hex" :show-alpha="false" @update:value="setHex" />
        <NInput :value="hex" @update:value="setHex" />
        <template v-if="info.ok">
          <p class="mono" @click="copy(`rgb(${info.r}, ${info.g}, ${info.b})`)">
            RGB({{ info.r }}, {{ info.g }}, {{ info.b }})
          </p>
          <p class="mono" @click="copy(`hsl(${info.hsl.h}, ${info.hsl.s}%, ${info.hsl.l}%)`)">
            HSL({{ info.hsl.h }}, {{ info.hsl.s }}%, {{ info.hsl.l }}%)
          </p>
        </template>
      </div>
    </div>
    <div class="panel panel-pad">
      <div class="grid">
        <button
          v-for="c in paletteRows"
          :key="c.hex"
          type="button"
          class="chip"
          @click="hex = c.hex; copy(c.hex)"
        >
          <span class="dot" :style="{ background: c.hex }" />
          <span>{{ c.name }}</span>
          <code class="mono">{{ c.hex }}</code>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.picker { display: grid; grid-template-columns: 160px 1fr; gap: 16px; }
.preview { min-height: 140px; border-radius: 14px; border: 1px solid var(--line); }
.fields { display: flex; flex-direction: column; gap: 10px; }
.fields p { margin: 0; cursor: pointer; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 8px; }
.chip {
  display: grid;
  grid-template-columns: 18px 1fr auto;
  gap: 8px;
  align-items: center;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #fff;
  cursor: pointer;
  text-align: left;
}
.dot { width: 18px; height: 18px; border-radius: 6px; border: 1px solid rgba(0,0,0,.08); }
code { font-size: 11px; color: var(--muted); }
@media (max-width: 700px) { .picker { grid-template-columns: 1fr; } }
</style>
