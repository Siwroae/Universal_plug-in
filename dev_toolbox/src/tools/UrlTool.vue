<script setup lang="ts">
import { ref } from "vue";
import { NButton, useMessage } from "naive-ui";
import DualPane from "@/components/DualPane.vue";

const SAMPLE = "https://example.com/search?q=码工箱";
const left = ref(SAMPLE);
const right = ref("");
const message = useMessage();

function run(fn: () => void) {
  try { fn(); } catch (e) { message.error(e instanceof Error ? e.message : String(e)); }
}
</script>

<template>
  <DualPane
    v-model:left="left"
    v-model:right="right"
    left-label="原始"
    right-label="结果"
    :sample-left="SAMPLE"
    download-name="url.txt"
  >
    <template #actions>
      <NButton type="primary" @click="run(() => { right = encodeURIComponent(left); })">encodeURIComponent</NButton>
      <NButton @click="run(() => { right = decodeURIComponent(left); })">decodeURIComponent</NButton>
      <NButton @click="run(() => { right = encodeURI(left); })">encodeURI</NButton>
      <NButton @click="run(() => { right = decodeURI(left); })">decodeURI</NButton>
    </template>
  </DualPane>
</template>
