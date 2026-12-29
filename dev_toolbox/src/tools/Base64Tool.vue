<script setup lang="ts">
import { ref } from "vue";
import { NButton, NSwitch, useMessage } from "naive-ui";
import DualPane from "@/components/DualPane.vue";
import { decodeBase64, encodeBase64 } from "@/utils/crypto";

const SAMPLE = "码工箱 Dev Toolbox";
const left = ref(SAMPLE);
const right = ref("");
const urlSafe = ref(false);
const message = useMessage();

function run(fn: () => void) {
  try { fn(); } catch (e) { message.error(e instanceof Error ? e.message : String(e)); }
}
</script>

<template>
  <DualPane
    v-model:left="left"
    v-model:right="right"
    left-label="文本"
    right-label="Base64"
    :sample-left="SAMPLE"
    download-name="base64.txt"
  >
    <template #actions>
      <NButton type="primary" @click="run(() => { right = encodeBase64(left, urlSafe); })">编码</NButton>
      <NButton @click="run(() => { right = decodeBase64(left, urlSafe); })">解码</NButton>
      <span class="hint">URL-safe</span>
      <NSwitch v-model:value="urlSafe" />
    </template>
  </DualPane>
</template>
