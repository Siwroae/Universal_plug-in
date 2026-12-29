<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NInputNumber, useMessage } from "naive-ui";
import DualPane from "@/components/DualPane.vue";
import { escapeJson, formatJson, minifyJson, unescapeJson } from "@/utils/json";
import { downloadText, downloadWithToast } from "@/utils/clipboard";

const SAMPLE = `{
  "welcome": "码工箱",
  "tools": ["json", "base64", "timestamp"],
  "ok": true
}`;

const left = ref(SAMPLE);
const right = ref("");
const indent = ref(2);
const status = ref("就绪");
const statusType = ref<"" | "ok" | "err">("");
const message = useMessage();

function apply(fn: () => void) {
  try {
    fn();
  } catch (e) {
    status.value = e instanceof Error ? e.message : String(e);
    statusType.value = "err";
  }
}

function doFormat() {
  apply(() => {
    const res = formatJson(left.value, indent.value || 2);
    if (!res.ok) {
      status.value = res.error.line
        ? `${res.error.message}（第 ${res.error.line} 行，第 ${res.error.column} 列）`
        : res.error.message;
      statusType.value = "err";
      return;
    }
    right.value = res.text;
    status.value = "JSON 合法，已格式化";
    statusType.value = "ok";
  });
}

function doMinify() {
  const res = minifyJson(left.value);
  if (!res.ok) {
    status.value = res.error.message;
    statusType.value = "err";
    return;
  }
  right.value = res.text;
  status.value = `已压缩，${res.text.length} 字符`;
  statusType.value = "ok";
}

function doEscape() {
  right.value = escapeJson(left.value);
  status.value = "已转义为 JSON 字符串";
  statusType.value = "ok";
}

function doUnescape() {
  const res = unescapeJson(left.value);
  if (!res.ok) {
    status.value = res.error.message;
    statusType.value = "err";
    return;
  }
  right.value = res.text;
  status.value = "已还原转义";
  statusType.value = "ok";
}

function doValidate() {
  const res = formatJson(left.value, indent.value || 2);
  if (!res.ok) {
    status.value = res.error.line
      ? `不合法：${res.error.message}（第 ${res.error.line} 行）`
      : `不合法：${res.error.message}`;
    statusType.value = "err";
    message.error(status.value);
    return;
  }
  status.value = "校验通过";
  statusType.value = "ok";
  message.success("JSON 合法");
}

async function doDownload() {
  await downloadWithToast(message, () => downloadText("data.json", right.value || left.value, "application/json"));
}

const sampleHint = computed(() => `缩进 ${indent.value} 空格`);
</script>

<template>
  <DualPane
    v-model:left="left"
    v-model:right="right"
    left-label="原始 JSON"
    right-label="结果"
    :status="status"
    :status-type="statusType"
    :sample-left="SAMPLE"
    download-name="data.json"
    right-readonly
  >
    <template #actions>
      <NButton type="primary" @click="doFormat">格式化</NButton>
      <NButton @click="doMinify">压缩一行</NButton>
      <NButton @click="doEscape">转义</NButton>
      <NButton @click="doUnescape">去转义</NButton>
      <NButton @click="doValidate">仅校验</NButton>
      <NInputNumber v-model:value="indent" :min="0" :max="8" style="width: 88px" />
      <span class="hint">{{ sampleHint }}</span>
      <NButton quaternary @click="doDownload">下载</NButton>
    </template>
  </DualPane>
</template>
