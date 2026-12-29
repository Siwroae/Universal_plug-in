<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton } from "naive-ui";
import { parseJson } from "@/utils/json";
import JsonTree from "@/components/JsonTree.vue";
import PaneActions from "@/components/PaneActions.vue";

const SAMPLE = `{"user":{"name":"Ada","roles":["admin","dev"],"active":true},"count":2}`;
const input = ref(SAMPLE);
const expandAll = ref(false);
const parsed = computed(() => parseJson(input.value));
const treeKey = ref(0);

function toggleExpand() {
  expandAll.value = !expandAll.value;
  treeKey.value += 1;
}
</script>

<template>
  <div class="tree-page">
    <div class="toolbar">
      <NButton size="small" @click="toggleExpand">{{ expandAll ? "折叠" : "展开全部" }}</NButton>
    </div>
    <div class="editor-grid">
      <div class="editor-col">
        <PaneActions label="JSON" :value="input" show-sample @clear="input = ''" @sample="input = SAMPLE" />
        <textarea v-model="input" class="box" spellcheck="false" />
      </div>
      <div class="editor-col panel panel-pad tree-pane">
        <label>
          <span>树形视图（点 key 可选复制；点值/路径可复制）</span>
          <NButton v-if="!parsed.ok" text type="error" size="tiny">{{ parsed.error.message }}</NButton>
        </label>
        <div v-if="parsed.ok" class="tree tree-scroll">
          <JsonTree :key="treeKey" :value="parsed.value" name="root" path="$" :expand-all="expandAll" />
        </div>
        <p v-else class="err">{{ parsed.error.line ? `第 ${parsed.error.line} 行：` : "" }}{{ parsed.error.message }}</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tree-page { display: flex; flex-direction: column; gap: 12px; }
.tree-pane { min-height: 0; }
.tree-scroll {
  flex: 1;
  min-height: 360px;
  max-height: min(70vh, 720px);
  overflow: auto;
  overscroll-behavior: contain;
  padding-right: 4px;
}
</style>
