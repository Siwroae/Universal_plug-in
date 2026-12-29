<script setup lang="ts">
import { ref } from "vue";
import { NButton } from "naive-ui";
import DualPane from "@/components/DualPane.vue";
import { escapeHtml, unescapeHtml } from "@/utils/crypto";

const SAMPLE = `<div class="box">码工箱 & JSON</div>`;
const left = ref(SAMPLE);
const right = ref("");
</script>

<template>
  <DualPane
    v-model:left="left"
    v-model:right="right"
    left-label="输入"
    right-label="输出"
    :sample-left="SAMPLE"
    download-name="html-escape.txt"
  >
    <template #actions>
      <NButton type="primary" @click="right = escapeHtml(left)">转义</NButton>
      <NButton @click="right = unescapeHtml(left)">还原</NButton>
    </template>
  </DualPane>
</template>
