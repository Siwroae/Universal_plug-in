<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NColorPicker, NInput, NInputNumber, useMessage } from "naive-ui";
import { copyText } from "@/utils/clipboard";

const front = ref("正面");
const back = ref("背面");
const frontBg = ref("#12263a");
const backBg = ref("#e8a317");
const width = ref(260);
const height = ref(160);
const radius = ref(16);
const flipped = ref(false);
const message = useMessage();

const cssText = computed(() =>
  [
    ".card {",
    `  width: ${width.value}px;`,
    `  height: ${height.value}px;`,
    "  perspective: 1000px;",
    "}",
    ".inner {",
    "  position: relative;",
    "  width: 100%; height: 100%;",
    "  transition: transform .6s;",
    "  transform-style: preserve-3d;",
    "}",
    ".card:hover .inner, .card.is-flipped .inner { transform: rotateY(180deg); }",
    ".face {",
    "  position: absolute; inset: 0;",
    "  display: grid; place-items: center;",
    `  border-radius: ${radius.value}px;`,
    "  backface-visibility: hidden;",
    "  color: #fff; font-weight: 600;",
    "}",
    `.front { background: ${frontBg.value}; }`,
    `.back { background: ${backBg.value}; transform: rotateY(180deg); color: #12263a; }`,
  ].join("\n"),
);

async function copy() {
  const ok = await copyText(cssText.value);
  message[ok ? "success" : "error"](ok ? "已复制 CSS" : "复制失败");
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <NInput v-model:value="front" style="width:120px" placeholder="正面" />
      <NInput v-model:value="back" style="width:120px" placeholder="背面" />
      <NColorPicker v-model:value="frontBg" :show-alpha="false" style="width:110px" />
      <NColorPicker v-model:value="backBg" :show-alpha="false" style="width:110px" />
      <label class="hint">宽 <NInputNumber v-model:value="width" :min="120" :max="420" style="width:100px" /></label>
      <label class="hint">高 <NInputNumber v-model:value="height" :min="100" :max="320" style="width:100px" /></label>
      <label class="hint">圆角 <NInputNumber v-model:value="radius" :min="0" :max="40" style="width:90px" /></label>
      <NButton @click="flipped = !flipped">{{ flipped ? "翻回" : "翻转" }}</NButton>
      <NButton type="primary" @click="copy">复制 CSS</NButton>
    </div>
    <div class="panel panel-pad stage">
      <div class="card" :class="{ 'is-flipped': flipped }" :style="{ width: width + 'px', height: height + 'px' }" @click="flipped = !flipped">
        <div class="inner">
          <div class="face front" :style="{ background: frontBg, borderRadius: radius + 'px' }">{{ front }}</div>
          <div class="face back" :style="{ background: backBg, borderRadius: radius + 'px' }">{{ back }}</div>
        </div>
      </div>
    </div>
    <pre class="panel panel-pad mono">{{ cssText }}</pre>
  </div>
</template>

<style scoped>
.stage { min-height: 260px; display: grid; place-items: center; background: #eef2f6; }
.card { perspective: 1000px; cursor: pointer; }
.inner {
  position: relative;
  width: 100%;
  height: 100%;
  transition: transform .6s;
  transform-style: preserve-3d;
}
.card.is-flipped .inner, .card:hover .inner { transform: rotateY(180deg); }
.face {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  backface-visibility: hidden;
  color: #fff;
  font-weight: 600;
  box-shadow: 0 12px 28px rgba(18, 38, 58, 0.16);
}
.back { transform: rotateY(180deg); color: #12263a; }
pre { margin: 0; white-space: pre-wrap; font-size: 12px; }
</style>
