<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, useMessage } from "naive-ui";
import DualPane from "@/components/DualPane.vue";
import { csvToJson, jsonToCsv, rowsToMarkdown, csvToRows } from "@/utils/office";
import { copyWithToast } from "@/utils/clipboard";

const SAMPLE = `name,age,city
Ada,30,Shanghai
Bob,28,Beijing`;
const left = ref(SAMPLE);
const right = ref("");
const status = ref("");
const statusType = ref<"" | "ok" | "err">("");
const message = useMessage();

const previewRows = computed(() => {
  try {
    return csvToRows(left.value).slice(0, 8);
  } catch {
    return [];
  }
});

function toJson() {
  try {
    right.value = JSON.stringify(csvToJson(left.value), null, 2);
    status.value = "CSV → JSON";
    statusType.value = "ok";
  } catch (e) {
    status.value = e instanceof Error ? e.message : String(e);
    statusType.value = "err";
  }
}

function toCsv() {
  try {
    right.value = jsonToCsv(left.value);
    status.value = "JSON → CSV";
    statusType.value = "ok";
  } catch (e) {
    status.value = e instanceof Error ? e.message : String(e);
    statusType.value = "err";
  }
}

async function copyMd() {
  try {
    const source = left.value.trim().startsWith("[") ? jsonToCsv(left.value) : left.value;
    await copyWithToast(rowsToMarkdown(csvToRows(source)), message, "已复制 Markdown 表");
  } catch (e) {
    message.error(e instanceof Error ? e.message : String(e));
  }
}
</script>

<template>
  <div class="csv-page">
    <DualPane
      v-model:left="left"
      v-model:right="right"
      left-label="CSV / JSON"
      right-label="结果"
      :status="status"
      :status-type="statusType"
      :sample-left="SAMPLE"
      download-name="data.csv"
    >
      <template #actions>
        <NButton type="primary" @click="toJson">CSV → JSON</NButton>
        <NButton @click="toCsv">JSON → CSV</NButton>
        <NButton @click="copyMd">复制 Markdown 表</NButton>
      </template>
    </DualPane>
    <div v-if="previewRows.length" class="panel panel-pad">
      <label>预览（前几行）</label>
      <table class="ref">
        <tbody>
          <tr v-for="(row, i) in previewRows" :key="i">
            <td v-for="(cell, j) in row" :key="j">{{ cell }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.csv-page { display: flex; flex-direction: column; gap: 12px; }
.ref { width: 100%; border-collapse: collapse; font-size: 13px; }
.ref td { border: 1px solid var(--line); padding: 6px 8px; }
</style>
