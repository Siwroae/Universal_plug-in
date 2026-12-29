<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NColorPicker, NInput, NInputNumber, useMessage } from "naive-ui";
import { hexToRgb, rgbToHex, rgbToHsl } from "@/utils/convert";
import { copyWithToast } from "@/utils/clipboard";

const hex = ref("#e8a317");
const r = ref(232);
const g = ref(163);
const b = ref(23);
const err = ref("");
const message = useMessage();

function fromHex(value: string) {
  try {
    const rgb = hexToRgb(value);
    hex.value = rgbToHex(rgb.r, rgb.g, rgb.b);
    r.value = rgb.r; g.value = rgb.g; b.value = rgb.b;
    err.value = "";
  } catch (e) {
    err.value = e instanceof Error ? e.message : "无效 HEX";
  }
}

function fromRgb() {
  hex.value = rgbToHex(r.value, g.value, b.value);
  err.value = "";
}

const hsl = computed(() => rgbToHsl(r.value, g.value, b.value));
const cssVars = computed(() => `--color: ${hex.value};\n--rgb: ${r.value}, ${g.value}, ${b.value};\n--hsl: ${hsl.value.h} ${hsl.value.s}% ${hsl.value.l}%;`);
</script>

<template>
  <div class="color-page">
    <div class="swatch" :style="{ background: hex }" />
    <div class="panel panel-pad" style="display:flex;flex-direction:column;gap:12px">
      <NColorPicker :value="hex" :show-alpha="false" @update:value="fromHex" />
      <NInput :value="hex" @update:value="fromHex" />
      <p v-if="err" class="err">{{ err }}</p>
      <div class="rgb-row">
        <label>R <NInputNumber v-model:value="r" :min="0" :max="255" @update:value="fromRgb" /></label>
        <label>G <NInputNumber v-model:value="g" :min="0" :max="255" @update:value="fromRgb" /></label>
        <label>B <NInputNumber v-model:value="b" :min="0" :max="255" @update:value="fromRgb" /></label>
      </div>
      <div class="toolbar">
        <NButton size="small" @click="copyWithToast(hex, message)">复制 HEX</NButton>
        <NButton size="small" @click="copyWithToast(`rgb(${r}, ${g}, ${b})`, message)">复制 RGB</NButton>
        <NButton size="small" @click="copyWithToast(`hsl(${hsl.h}, ${hsl.s}%, ${hsl.l}%)`, message)">复制 HSL</NButton>
        <NButton size="small" @click="copyWithToast(cssVars, message)">复制 CSS 变量</NButton>
      </div>
      <p class="mono">RGB({{ r }}, {{ g }}, {{ b }})</p>
      <p class="mono">HSL({{ hsl.h }}, {{ hsl.s }}%, {{ hsl.l }}%)</p>
    </div>
  </div>
</template>

<style scoped>
.color-page { display: grid; grid-template-columns: 220px 1fr; gap: 16px; }
.swatch { min-height: 220px; border-radius: 18px; border: 1px solid var(--line); box-shadow: var(--shadow); }
.rgb-row { display: flex; gap: 12px; flex-wrap: wrap; align-items: center; }
.rgb-row label { display: inline-flex; align-items: center; gap: 6px; }
@media (max-width: 800px) { .color-page { grid-template-columns: 1fr; } }
</style>
