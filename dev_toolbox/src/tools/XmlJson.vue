<script setup lang="ts">
import { ref } from "vue";
import { NButton, useMessage } from "naive-ui";
import DualPane from "@/components/DualPane.vue";
import { jsonTextToXml, prettyXml, xmlToJson } from "@/utils/xml";

const left = ref(`{"user":{"name":"Ada","id":1}}`);
const right = ref("");
const status = ref("");
const statusType = ref<"" | "ok" | "err">("");
const message = useMessage();

function toXml() {
  try {
    right.value = jsonTextToXml(left.value);
    status.value = "已转换为 XML";
    statusType.value = "ok";
  } catch (e) {
    status.value = e instanceof Error ? e.message : String(e);
    statusType.value = "err";
    message.error(status.value);
  }
}

function toJson() {
  try {
    const value = xmlToJson(left.value);
    right.value = JSON.stringify(value, null, 2);
    status.value = "已转换为 JSON";
    statusType.value = "ok";
  } catch (e) {
    status.value = e instanceof Error ? e.message : String(e);
    statusType.value = "err";
    message.error(status.value);
  }
}

function beautify() {
  try {
    right.value = prettyXml(left.value);
    status.value = "已美化 XML";
    statusType.value = "ok";
  } catch (e) {
    status.value = e instanceof Error ? e.message : String(e);
    statusType.value = "err";
    message.error(status.value);
  }
}
</script>

<template>
  <DualPane
    v-model:left="left"
    v-model:right="right"
    left-label="输入"
    right-label="输出"
    :status="status"
    :status-type="statusType"
    download-name="xml-json.txt"
  >
    <template #actions>
      <NButton type="primary" @click="toXml">JSON → XML</NButton>
      <NButton @click="toJson">XML → JSON</NButton>
      <NButton @click="beautify">美化 XML</NButton>
    </template>
  </DualPane>
</template>
