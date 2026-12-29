<script setup lang="ts">
import { ref } from "vue";
import { NButton, NSelect, useMessage } from "naive-ui";
import DualPane from "@/components/DualPane.vue";
import { html as beautifyHtml, css as beautifyCss } from "js-beautify";
import { format as formatSql } from "sql-formatter";
import { minifyXml, prettyXml } from "@/utils/xml";

const props = defineProps<{ mode: "sql" | "html" | "css" | "xml" }>();
const samples: Record<string, string> = {
  sql: "select id,name from users where active=1 order by id desc",
  html: "<div class='wrap'><p>hello</p></div>",
  css: ".card{display:flex;gap:8px} .card h3{margin:0}",
  xml: "<root><user><name>Ada</name></user></root>",
};
const left = ref(samples[props.mode]);
const right = ref("");
const status = ref("");
const statusType = ref<"" | "ok" | "err">("");
const dialect = ref<"sql" | "mysql" | "postgresql" | "sqlite">("sql");
const message = useMessage();
const downloadName = `${props.mode}-formatted.${props.mode === "sql" ? "sql" : props.mode}`;

const dialects = [
  { label: "标准 SQL", value: "sql" },
  { label: "MySQL", value: "mysql" },
  { label: "PostgreSQL", value: "postgresql" },
  { label: "SQLite", value: "sqlite" },
];

function pretty() {
  try {
    if (props.mode === "sql") {
      right.value = formatSql(left.value, { language: dialect.value });
    } else if (props.mode === "html") right.value = beautifyHtml(left.value, { indent_size: 2 });
    else if (props.mode === "css") right.value = beautifyCss(left.value, { indent_size: 2 });
    else right.value = prettyXml(left.value);
    status.value = "已格式化";
    statusType.value = "ok";
  } catch (e) {
    status.value = e instanceof Error ? e.message : String(e);
    statusType.value = "err";
    message.error(status.value);
  }
}

function minify() {
  try {
    if (props.mode === "sql") right.value = left.value.replace(/\s+/g, " ").trim();
    else if (props.mode === "html") right.value = left.value.replace(/>\s+</g, "><").replace(/\s+/g, " ").trim();
    else if (props.mode === "css") right.value = left.value.replace(/\/\*[\s\S]*?\*\//g, "").replace(/\s+/g, " ").replace(/\s*([{}:;,])\s*/g, "$1").trim();
    else right.value = minifyXml(left.value);
    status.value = "已压缩";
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
    left-label="源码"
    right-label="结果"
    :status="status"
    :status-type="statusType"
    :sample-left="samples[mode]"
    :download-name="downloadName"
    right-readonly
  >
    <template #actions>
      <NSelect v-if="mode === 'sql'" v-model:value="dialect" :options="dialects" style="width: 140px" />
      <NButton type="primary" @click="pretty">格式化</NButton>
      <NButton @click="minify">压缩</NButton>
    </template>
  </DualPane>
</template>
