<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { NButton, NSpace, useMessage } from "naive-ui";
import JsonTree from "@/components/JsonTree.vue";
import PaneActions from "@/components/PaneActions.vue";
import { collectDiffKinds, diffJson, flattenDiff, parseJson, previewValue, type DiffKind, type DiffNode } from "@/utils/json";
import { copyWithToast } from "@/utils/clipboard";

const SAMPLE_A = `{
  "name": "Ada",
  "age": 30,
  "tags": ["vue", "json"],
  "profile": { "city": "Shanghai", "level": 2 }
}`;
const SAMPLE_B = `{
  "name": "Ada",
  "age": 31,
  "tags": ["vue", "ts"],
  "ok": true,
  "profile": { "city": "Shanghai", "level": 3 }
}`;

const left = ref(SAMPLE_A);
const right = ref(SAMPLE_B);

type ViewState =
  | { ok: false; message: string }
  | {
      ok: true;
      left: unknown;
      right: unknown;
      kinds: Record<string, DiffKind>;
      rows: DiffNode[];
      same: boolean;
    };

const view = ref<ViewState | null>(null);
const viewKey = ref(0);
const expandAll = ref(false);
const message = useMessage();
let timer: number | undefined;

function displayValue(value: unknown) {
  return value === undefined ? "—" : previewValue(value);
}

function generate() {
  const a = parseJson(left.value);
  const b = parseJson(right.value);
  if (!a.ok) {
    view.value = { ok: false, message: `JSON A：${a.error.line ? `第 ${a.error.line} 行，` : ""}${a.error.message}` };
    return;
  }
  if (!b.ok) {
    view.value = { ok: false, message: `JSON B：${b.error.line ? `第 ${b.error.line} 行，` : ""}${b.error.message}` };
    return;
  }
  const tree = diffJson(a.value, b.value);
  const rows = flattenDiff(tree);
  viewKey.value += 1;
  view.value = {
    ok: true,
    left: a.value,
    right: b.value,
    kinds: collectDiffKinds(tree),
    rows,
    same: rows.length === 0,
  };
}

function schedule() {
  window.clearTimeout(timer);
  timer = window.setTimeout(generate, 280);
}

watch([left, right], schedule, { immediate: true });

function swap() {
  const t = left.value;
  left.value = right.value;
  right.value = t;
}

function fillSample() {
  left.value = SAMPLE_A;
  right.value = SAMPLE_B;
}

async function copyDiff() {
  if (!view.value?.ok || view.value.same) {
    message.warning("没有差异可复制");
    return;
  }
  const text = view.value.rows
    .map((r) => `${r.path}\t${r.kind}\t${displayValue(r.left)}\t→\t${displayValue(r.right)}`)
    .join("\n");
  await copyWithToast(text, message, "已复制差异明细");
}

const counts = computed(() => {
  if (!view.value?.ok) return { added: 0, removed: 0, changed: 0 };
  return view.value.rows.reduce(
    (acc, row) => {
      if (row.kind === "added") acc.added += 1;
      else if (row.kind === "removed") acc.removed += 1;
      else if (row.kind === "changed") acc.changed += 1;
      return acc;
    },
    { added: 0, removed: 0, changed: 0 },
  );
});

function kindLabel(kind: DiffKind) {
  if (kind === "added") return "新增";
  if (kind === "removed") return "删除";
  if (kind === "changed") return "变更";
  return "相同";
}
</script>

<template>
  <div class="compare">
    <div class="toolbar">
      <NButton type="primary" @click="generate">刷新对比</NButton>
      <NButton @click="swap">交换 A↔B</NButton>
      <NButton quaternary @click="fillSample">填入示例</NButton>
      <NButton quaternary @click="expandAll = !expandAll">{{ expandAll ? "折叠差异外" : "展开全部" }}</NButton>
      <NButton quaternary :disabled="!view?.ok || view.same" @click="copyDiff">复制差异</NButton>
      <NSpace v-if="view?.ok" :size="12">
        <span class="hint">新增 {{ counts.added }}</span>
        <span class="hint">删除 {{ counts.removed }}</span>
        <span class="hint">变更 {{ counts.changed }}</span>
      </NSpace>
      <span class="legend">
        <i class="dot added" />新增
        <i class="dot removed" />删除
        <i class="dot changed" />变更
      </span>
    </div>

    <div class="editor-grid compact">
      <div class="editor-col">
        <PaneActions label="JSON A" :value="left" show-sample @clear="left = ''" @sample="left = SAMPLE_A" />
        <textarea v-model="left" class="box" spellcheck="false" />
      </div>
      <div class="editor-col">
        <PaneActions label="JSON B" :value="right" show-sample @clear="right = ''" @sample="right = SAMPLE_B" />
        <textarea v-model="right" class="box" spellcheck="false" />
      </div>
    </div>

    <p v-if="view && !view.ok" class="err">{{ view.message }}</p>

    <div v-else-if="view?.ok" class="views">
      <p v-if="view.same" class="ok">两份 JSON 内容一致</p>
      <div class="editor-grid trees">
        <div class="editor-col panel panel-pad">
          <label>视图 A</label>
          <div class="tree">
            <JsonTree
              :key="`l-${viewKey}-${expandAll}`"
              :value="view.left"
              name="root"
              path="$"
              :kinds="view.kinds"
              side="left"
              :expand-all="expandAll"
            />
          </div>
        </div>
        <div class="editor-col panel panel-pad">
          <label>视图 B</label>
          <div class="tree">
            <JsonTree
              :key="`r-${viewKey}-${expandAll}`"
              :value="view.right"
              name="root"
              path="$"
              :kinds="view.kinds"
              side="right"
              :expand-all="expandAll"
            />
          </div>
        </div>
      </div>

      <div v-if="!view.same" class="panel panel-pad">
        <label>差异明细（点击路径可复制）</label>
        <div class="diff-list">
          <div
            v-for="row in view.rows"
            :key="row.path"
            class="diff-row"
            :class="`diff-${row.kind}`"
            @click="copyWithToast(row.path, message, '已复制路径')"
          >
            <strong>{{ row.path }}</strong>
            <span>{{ kindLabel(row.kind) }}</span>
            <code>{{ displayValue(row.left) }}</code>
            <span>→</span>
            <code>{{ displayValue(row.right) }}</code>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.compare { display: flex; flex-direction: column; gap: 12px; }
.compact { min-height: 220px; }
.compact textarea.box { min-height: 180px; }
.trees { min-height: 280px; align-items: stretch; }
.trees .panel {
  overflow: auto;
  min-height: 280px;
  max-height: min(60vh, 560px);
  overscroll-behavior: contain;
}
.legend {
  margin-left: auto;
  display: flex;
  gap: 10px;
  align-items: center;
  color: var(--muted);
  font-size: 12px;
}
.dot {
  width: 10px;
  height: 10px;
  border-radius: 3px;
  display: inline-block;
  margin-right: 4px;
}
.dot.added { background: #12b76a; }
.dot.removed { background: #f04438; }
.dot.changed { background: #f79009; }
.diff-list { display: flex; flex-direction: column; gap: 8px; }
.diff-row {
  display: grid;
  grid-template-columns: minmax(160px, 220px) 52px 1fr auto 1fr;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 10px;
  font-size: 13px;
  align-items: center;
  cursor: pointer;
}
.diff-row:hover { outline: 1px solid rgba(232, 163, 23, 0.35); }
.diff-added { background: #ecfdf3; }
.diff-removed { background: #fef3f2; }
.diff-changed { background: #fffbeb; }
code { font-family: var(--mono); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
