<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NInputNumber, NSelect, useMessage } from "naive-ui";
import { copyWithToast, downloadText, downloadWithToast } from "@/utils/clipboard";

const direction = ref("row");
const justify = ref("flex-start");
const align = ref("stretch");
const wrap = ref("nowrap");
const gap = ref(12);
const count = ref(4);
const childFlex = ref("0 1 auto");
const childAlign = ref("auto");

const dirs = [
  { label: "row", value: "row" },
  { label: "row-reverse", value: "row-reverse" },
  { label: "column", value: "column" },
  { label: "column-reverse", value: "column-reverse" },
];
const justifies = ["flex-start", "flex-end", "center", "space-between", "space-around", "space-evenly"].map((v) => ({ label: v, value: v }));
const aligns = ["stretch", "flex-start", "flex-end", "center", "baseline"].map((v) => ({ label: v, value: v }));
const wraps = ["nowrap", "wrap", "wrap-reverse"].map((v) => ({ label: v, value: v }));
const childAligns = ["auto", "stretch", "flex-start", "flex-end", "center", "baseline"].map((v) => ({ label: v, value: v }));
const flexPresets = [
  { label: "auto", value: "0 1 auto" },
  { label: "1", value: "1 1 0%" },
  { label: "none", value: "none" },
];

const styleObj = computed(() => ({
  display: "flex",
  flexDirection: direction.value as any,
  justifyContent: justify.value,
  alignItems: align.value,
  flexWrap: wrap.value as any,
  gap: `${gap.value}px`,
}));

const itemStyle = computed(() => ({
  flex: childFlex.value,
  alignSelf: childAlign.value === "auto" ? undefined : childAlign.value,
}));

const cssText = computed(() =>
  [
    ".container {",
    "  display: flex;",
    `  flex-direction: ${direction.value};`,
    `  justify-content: ${justify.value};`,
    `  align-items: ${align.value};`,
    `  flex-wrap: ${wrap.value};`,
    `  gap: ${gap.value}px;`,
    "}",
    ".item {",
    `  flex: ${childFlex.value};`,
    ...(childAlign.value !== "auto" ? [`  align-self: ${childAlign.value};`] : []),
    "}",
  ].join("\n"),
);

const message = useMessage();
async function copy() {
  await copyWithToast(cssText.value, message, "已复制 CSS");
}
async function downloadCss() {
  await downloadWithToast(message, () => downloadText("flex.css", cssText.value, "text/css"));
}
</script>

<template>
  <div class="page">
    <div class="panel panel-pad controls">
      <label>方向 <NSelect v-model:value="direction" :options="dirs" /></label>
      <label>主轴对齐 <NSelect v-model:value="justify" :options="justifies" /></label>
      <label>交叉轴 <NSelect v-model:value="align" :options="aligns" /></label>
      <label>换行 <NSelect v-model:value="wrap" :options="wraps" /></label>
      <label>间距 <NInputNumber v-model:value="gap" :min="0" :max="64" /></label>
      <label>子项数 <NInputNumber v-model:value="count" :min="1" :max="12" /></label>
      <label>子项 flex <NSelect v-model:value="childFlex" :options="flexPresets" /></label>
      <label>子项 align-self <NSelect v-model:value="childAlign" :options="childAligns" /></label>
      <div class="btn-row">
        <NButton type="primary" @click="copy">复制 CSS</NButton>
        <NButton @click="downloadCss">下载 CSS</NButton>
      </div>
    </div>
    <div class="editor-grid">
      <div class="panel panel-pad preview" :style="styleObj">
        <div v-for="i in count" :key="i" class="item" :style="itemStyle">{{ i }}</div>
      </div>
      <pre class="panel panel-pad mono">{{ cssText }}</pre>
    </div>
  </div>
</template>

<style scoped>
.controls { display: flex; flex-wrap: wrap; align-items: flex-end; gap: 10px; }
label { display: flex; flex-direction: column; gap: 6px; font-size: 12px; color: var(--muted); min-width: 140px; flex: 1 1 140px; }
.btn-row { display: flex; align-items: center; gap: 8px; margin-left: auto; flex: 0 0 auto; }
.preview {
  min-height: 280px;
  background:
    linear-gradient(90deg, rgba(27,58,85,.04) 1px, transparent 1px) 0 0 / 20px 20px,
    linear-gradient(rgba(27,58,85,.04) 1px, transparent 1px) 0 0 / 20px 20px,
    #fff;
}
.item {
  min-width: 56px;
  min-height: 56px;
  padding: 12px 16px;
  border-radius: 10px;
  background: linear-gradient(135deg, #e8a317, #f0b429);
  color: #12263a;
  font-weight: 700;
  display: grid;
  place-items: center;
}
pre { margin: 0; white-space: pre-wrap; font-size: 13px; line-height: 1.6; }
</style>
