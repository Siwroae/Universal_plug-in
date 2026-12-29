<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NInputNumber, useMessage } from "naive-ui";
import { copyWithToast } from "@/utils/clipboard";

const root = ref(16);
const parent = ref(16);
const vw = ref(375);
const vh = ref(667);
const px = ref(16);
const message = useMessage();

const presets = [
  { name: "iPhone 375", w: 375, h: 667 },
  { name: "iPhone 390", w: 390, h: 844 },
  { name: "设计稿 750", w: 750, h: 1334 },
];

const rem = computed(() => +(px.value / root.value).toFixed(4));
const em = computed(() => +(px.value / parent.value).toFixed(4));
const vwUnit = computed(() => +((px.value / vw.value) * 100).toFixed(4));
const vhUnit = computed(() => +((px.value / vh.value) * 100).toFixed(4));
const formula = computed(
  () => `${px.value}px = ${rem.value}rem = ${em.value}em = ${vwUnit.value}vw = ${vhUnit.value}vh（根 ${root.value}px，父 ${parent.value}px，视口 ${vw.value}×${vh.value}）`,
);

function setRem(v: number | null) {
  px.value = +((Number(v) || 0) * root.value).toFixed(2);
}
function setEm(v: number | null) {
  px.value = +((Number(v) || 0) * parent.value).toFixed(2);
}
function setVw(v: number | null) {
  px.value = +(((Number(v) || 0) / 100) * vw.value).toFixed(2);
}
function setVh(v: number | null) {
  px.value = +(((Number(v) || 0) / 100) * vh.value).toFixed(2);
}

function applyPreset(w: number, h: number) {
  vw.value = w;
  vh.value = h;
}
</script>

<template>
  <div class="unit-page">
    <div class="toolbar">
      <NButton v-for="p in presets" :key="p.name" size="small" @click="applyPreset(p.w, p.h)">{{ p.name }}</NButton>
      <NButton size="small" @click="copyWithToast(formula, message)">复制换算结果</NButton>
    </div>
    <div class="panel panel-pad grid">
      <label>根字号 (html / rem)
        <NInputNumber v-model:value="root" :min="8" :max="32" />
      </label>
      <label>父字号 (em)
        <NInputNumber v-model:value="parent" :min="8" :max="64" />
      </label>
      <label>视口宽 (设计稿)
        <NInputNumber v-model:value="vw" :min="1" :max="4000" />
      </label>
      <label>视口高
        <NInputNumber v-model:value="vh" :min="1" :max="4000" />
      </label>
    </div>
    <div class="panel panel-pad grid">
      <label>px <NInputNumber v-model:value="px" :min="0" :step="0.1" /></label>
      <label>rem <NInputNumber :value="rem" :step="0.01" @update:value="setRem" /></label>
      <label>em <NInputNumber :value="em" :step="0.01" @update:value="setEm" /></label>
      <label>vw <NInputNumber :value="vwUnit" :step="0.01" @update:value="setVw" /></label>
      <label>vh <NInputNumber :value="vhUnit" :step="0.01" @update:value="setVh" /></label>
    </div>
    <p class="hint mono">{{ formula }}</p>
  </div>
</template>

<style scoped>
.unit-page { display: flex; flex-direction: column; gap: 12px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 12px; }
label { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--muted); }
</style>
