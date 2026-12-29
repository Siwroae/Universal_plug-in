<script setup lang="ts">
import { ref, watch } from "vue";
import { NButton, NInputNumber, NSelect, useMessage } from "naive-ui";
import QRCode from "qrcode";
import { downloadDataUrl, downloadWithToast } from "@/utils/clipboard";

const text = ref("https://example.com");
const size = ref(256);
const level = ref<"L" | "M" | "Q" | "H">("M");
const dataUrl = ref("");
const error = ref("");
const message = useMessage();

const levelOptions = [
  { label: "L · 低", value: "L" },
  { label: "M · 中", value: "M" },
  { label: "Q · 较高", value: "Q" },
  { label: "H · 高", value: "H" },
];

async function render() {
  try {
    error.value = "";
    dataUrl.value = await QRCode.toDataURL(text.value || " ", {
      width: size.value,
      margin: 1,
      errorCorrectionLevel: level.value,
    });
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e);
  }
}

async function download() {
  if (!dataUrl.value) return;
  await downloadWithToast(message, () => downloadDataUrl("qrcode.png", dataUrl.value));
}

watch([text, size, level], render, { immediate: true });
</script>

<template>
  <div class="qr-page">
    <div class="panel panel-pad" style="display:flex;flex-direction:column;gap:12px">
      <textarea v-model="text" class="box" style="min-height:180px" />
      <label>尺寸 <NInputNumber v-model:value="size" :min="128" :max="1024" :step="32" /></label>
      <label>纠错等级 <NSelect v-model:value="level" :options="levelOptions" style="width: 160px" /></label>
      <NButton type="primary" :disabled="!dataUrl" @click="download">下载 PNG</NButton>
      <p v-if="error" class="err">{{ error }}</p>
    </div>
    <div class="panel panel-pad" style="display:grid;place-items:center">
      <img v-if="dataUrl" :src="dataUrl" alt="二维码" />
    </div>
  </div>
</template>

<style scoped>
.qr-page { display: grid; grid-template-columns: 1fr 320px; gap: 16px; }
@media (max-width: 800px) { .qr-page { grid-template-columns: 1fr; } }
</style>
