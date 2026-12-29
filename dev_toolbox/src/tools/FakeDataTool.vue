<script setup lang="ts">
import { ref } from "vue";
import { NButton, NInputNumber, NSelect, useMessage } from "naive-ui";
import { fakeRecords, lorem } from "@/utils/fakeData";
import { copyWithToast, downloadText, downloadWithToast } from "@/utils/clipboard";

const count = ref(5);
const paragraphs = ref(2);
const lang = ref<"zh" | "en">("zh");
const output = ref("");
const message = useMessage();

const langOptions = [
  { label: "中文占位", value: "zh" },
  { label: "英文 Lorem", value: "en" },
];

function genJson() {
  output.value = JSON.stringify(fakeRecords(count.value), null, 2);
}

function genLorem() {
  output.value = lorem(paragraphs.value, lang.value);
}

async function copyOut() {
  await copyWithToast(output.value, message);
}

async function downloadOut() {
  await downloadWithToast(message, () => downloadText("mock-data.json", output.value, "application/json"));
}

genJson();
</script>

<template>
  <div class="fake-page">
    <div class="toolbar">
      <span class="hint">条数</span>
      <NInputNumber v-model:value="count" :min="1" :max="200" style="width: 100px" />
      <NButton type="primary" @click="genJson">生成用户 JSON</NButton>
      <NSelect v-model:value="lang" :options="langOptions" style="width: 130px" />
      <NInputNumber v-model:value="paragraphs" :min="1" :max="20" style="width: 90px" />
      <NButton @click="genLorem">生成占位段落</NButton>
      <NButton @click="copyOut" :disabled="!output">复制</NButton>
      <NButton @click="downloadOut" :disabled="!output">下载</NButton>
    </div>
    <p class="hint">本地随机生成，用于接口联调与 UI 占位，不联网。</p>
    <textarea v-model="output" class="box" spellcheck="false" />
  </div>
</template>

<style scoped>
.fake-page { display: flex; flex-direction: column; gap: 12px; }
.fake-page textarea.box { min-height: 420px; }
</style>
