<script setup lang="ts">
import { ref } from "vue";
import { NButton, useMessage } from "naive-ui";
import { copyText } from "@/utils/clipboard";

const dataUrl = ref("");
const info = ref("");
const message = useMessage();

function onFile(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    dataUrl.value = String(reader.result || "");
    info.value = `${file.name} · ${(file.size / 1024).toFixed(1)} KB · Base64 ${(dataUrl.value.length / 1024).toFixed(1)} KB`;
  };
  reader.readAsDataURL(file);
}

async function copy(all = true) {
  const text = all ? dataUrl.value : dataUrl.value.replace(/^data:[^;]+;base64,/, "");
  const ok = await copyText(text);
  message[ok ? "success" : "error"](ok ? "已复制" : "复制失败");
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <input type="file" accept="image/*" @change="onFile" />
      <NButton type="primary" :disabled="!dataUrl" @click="copy(true)">复制 Data URL</NButton>
      <NButton :disabled="!dataUrl" @click="copy(false)">仅复制 Base64</NButton>
    </div>
    <p class="hint">{{ info }}</p>
    <div class="editor-grid" v-if="dataUrl">
      <img :src="dataUrl" class="preview panel" alt="preview" />
      <textarea class="box" :value="dataUrl" readonly />
    </div>
  </div>
</template>

<style scoped>
.preview { max-width: 100%; max-height: 360px; object-fit: contain; border-radius: 14px; border: 1px solid var(--line); background: #fff; }
</style>
