<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, useMessage } from "naive-ui";
import PaneActions from "@/components/PaneActions.vue";
import { diffLines, unifiedDiff } from "@/utils/textDiff";
import { copyWithToast, downloadText, downloadWithToast } from "@/utils/clipboard";

const SAMPLE_A = `function hello() {
  console.log("a");
  return 1;
}`;
const SAMPLE_B = `function hello() {
  console.log("b");
  console.log("extra");
  return 2;
}`;

const left = ref(SAMPLE_A);
const right = ref(SAMPLE_B);
const message = useMessage();
const rows = computed(() => diffLines(left.value, right.value));
const stats = computed(() => {
  let added = 0;
  let removed = 0;
  for (const r of rows.value) {
    if (r.kind === "added") added++;
    if (r.kind === "removed") removed++;
  }
  return { added, removed, same: rows.value.length - added - removed };
});

function swap() {
  const t = left.value;
  left.value = right.value;
  right.value = t;
}

async function copyUnified() {
  await copyWithToast(unifiedDiff(left.value, right.value), message, "已复制 unified diff");
}

async function downloadUnified() {
  await downloadWithToast(message, () => downloadText("diff.patch", unifiedDiff(left.value, right.value)));
}
</script>

<template>
  <div class="diff-page">
    <div class="toolbar">
      <NButton @click="swap">交换两侧</NButton>
      <NButton quaternary @click="left = SAMPLE_A; right = SAMPLE_B">填入示例</NButton>
      <NButton @click="copyUnified">复制 Diff</NButton>
      <NButton @click="downloadUnified">下载 Diff</NButton>
      <span class="hint">相同 {{ stats.same }} · 新增 {{ stats.added }} · 删除 {{ stats.removed }}</span>
    </div>
    <div class="editor-grid compact">
      <div class="editor-col">
        <PaneActions label="文本 A" :value="left" @clear="left = ''" />
        <textarea v-model="left" class="box" spellcheck="false" />
      </div>
      <div class="editor-col">
        <PaneActions label="文本 B" :value="right" @clear="right = ''" />
        <textarea v-model="right" class="box" spellcheck="false" />
      </div>
    </div>
    <div class="panel panel-pad view">
      <div v-for="(row, i) in rows" :key="i" class="line" :class="row.kind">
        <span class="no">{{ row.leftNo ?? "" }}</span>
        <span class="no">{{ row.rightNo ?? "" }}</span>
        <span class="mark">{{ row.kind === "added" ? "+" : row.kind === "removed" ? "-" : " " }}</span>
        <code>{{ row.kind === "added" ? row.right : row.left }}</code>
      </div>
    </div>
  </div>
</template>

<style scoped>
.diff-page { display: flex; flex-direction: column; gap: 12px; }
.compact textarea.box { min-height: 160px; }
.view { font-family: var(--mono); font-size: 13px; max-height: 420px; overflow: auto; }
.line { display: grid; grid-template-columns: 40px 40px 16px 1fr; gap: 6px; padding: 2px 6px; border-radius: 4px; white-space: pre-wrap; }
.line.added { background: #ecfdf3; }
.line.removed { background: #fef3f2; }
.no { color: #98a2b3; text-align: right; }
.mark { color: #667085; }
</style>
