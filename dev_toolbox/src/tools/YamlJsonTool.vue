<script setup lang="ts">
import { ref } from "vue";
import { NButton, NSelect, useMessage } from "naive-ui";
import DualPane from "@/components/DualPane.vue";
import { dump as yamlDump, load as yamlLoad } from "js-yaml";
import { jsonToToml, tomlToJson } from "@/utils/yamlToml";

const SAMPLE_JSON = `{
  "name": "码工箱",
  "version": 1,
  "features": ["json", "yaml"],
  "db": { "host": "127.0.0.1", "port": 5432 }
}`;

const left = ref(SAMPLE_JSON);
const right = ref("");
const status = ref("");
const statusType = ref<"" | "ok" | "err">("");
const mode = ref<"yaml" | "toml">("yaml");
const message = useMessage();

const modeOptions = [
  { label: "YAML", value: "yaml" },
  { label: "TOML（简易）", value: "toml" },
];

function setOk(msg: string) {
  status.value = msg;
  statusType.value = "ok";
}
function setErr(e: unknown) {
  status.value = e instanceof Error ? e.message : String(e);
  statusType.value = "err";
  message.error(status.value);
}

function toConfig() {
  try {
    const data = JSON.parse(left.value);
    right.value = mode.value === "yaml" ? yamlDump(data, { lineWidth: 100 }) : jsonToToml(data);
    setOk(`已转为 ${mode.value.toUpperCase()}`);
  } catch (e) {
    setErr(e);
  }
}

function toJson() {
  try {
    const data = mode.value === "yaml" ? yamlLoad(left.value) : tomlToJson(left.value);
    right.value = JSON.stringify(data, null, 2);
    setOk("已转为 JSON");
  } catch (e) {
    setErr(e);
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
    :sample-left="SAMPLE_JSON"
    download-name="config.txt"
    right-readonly
  >
    <template #actions>
      <NSelect v-model:value="mode" :options="modeOptions" style="width: 140px" />
      <NButton type="primary" @click="toConfig">JSON → {{ mode.toUpperCase() }}</NButton>
      <NButton @click="toJson">{{ mode.toUpperCase() }} → JSON</NButton>
    </template>
  </DualPane>
</template>
