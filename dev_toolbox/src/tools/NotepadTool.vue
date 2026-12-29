<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { persistGet, persistSet } from "@/utils/persist";

const KEY = "devtoolbox.notepad";
const text = ref("");
const ready = ref(false);

onMounted(() => {
  text.value = persistGet(KEY) || "";
  ready.value = true;
});

watch(text, (v) => {
  if (ready.value) persistSet(KEY, v);
});
</script>

<template>
  <div class="page">
    <p class="hint">内容自动保存在本机，关闭软件后再打开仍然还在。</p>
    <textarea v-model="text" class="box" spellcheck="false" placeholder="写点什么…" />
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 8px; height: calc(100vh - 180px); min-height: 360px; }
.box { flex: 1; min-height: 280px; }
</style>
