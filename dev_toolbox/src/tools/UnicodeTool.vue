<script setup lang="ts">
import { ref } from "vue";
import { NButton, useMessage } from "naive-ui";
import DualPane from "@/components/DualPane.vue";
import { fromUnicode, fromUtf8Bytes, toUnicode, toUtf8Bytes } from "@/utils/crypto";

const SAMPLE = "码工箱 🙂";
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
    left-label="输入"
    right-label="输出"
    :sample-left="SAMPLE"
    download-name="unicode.txt"
  >
    <template #actions>
      <NButton type="primary" @click="run(() => { right = toUnicode(left); })">转 \\uXXXX</NButton>
      <NButton @click="run(() => { right = fromUnicode(left); })">还原 Unicode</NButton>
      <NButton @click="run(() => { right = toUtf8Bytes(left); })">UTF-8 字节</NButton>
      <NButton @click="run(() => { right = fromUtf8Bytes(left); })">字节还原</NButton>
    </template>
  </DualPane>
</template>
