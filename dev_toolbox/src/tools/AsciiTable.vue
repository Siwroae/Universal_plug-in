<script setup lang="ts">
import { computed, ref } from "vue";
import { NEmpty, NInput, useMessage } from "naive-ui";
import { asciiRows } from "@/data/tables";
import { copyWithToast } from "@/utils/clipboard";

const q = ref("");
const all = asciiRows();
const message = useMessage();
const rows = computed(() => {
  const s = q.value.trim().toLowerCase();
  if (!s) return all;
  return all.filter((r) => `${r.code} ${r.hex} ${r.oct} ${r.char}`.toLowerCase().includes(s));
});

async function copyRow(row: (typeof all)[number]) {
  await copyWithToast(`${row.code}\t${row.hex}\t${row.oct}\t${row.char}`, message);
}
</script>

<template>
  <div class="ascii-page">
    <NInput v-model:value="q" placeholder="搜索字符、十进制、十六进制或八进制" clearable />
    <div class="panel">
      <table v-if="rows.length" class="ref">
        <thead><tr><th>DEC</th><th>HEX</th><th>OCT</th><th>字符 / 名称</th></tr></thead>
        <tbody>
          <tr v-for="row in rows" :key="row.code" class="click" title="点击复制" @click="copyRow(row)">
            <td class="mono">{{ row.code }}</td>
            <td class="mono">{{ row.hex }}</td>
            <td class="mono">{{ row.oct }}</td>
            <td>{{ row.char }}</td>
          </tr>
        </tbody>
      </table>
      <div v-else class="empty"><NEmpty description="没有匹配的字符" /></div>
    </div>
  </div>
</template>

<style scoped>
.ascii-page { display: flex; flex-direction: column; gap: 12px; }
.ref { width: 100%; border-collapse: collapse; }
th, td { text-align: left; padding: 8px 14px; border-bottom: 1px solid var(--line); }
.click { cursor: pointer; }
.click:hover { background: rgba(232, 163, 23, 0.08); }
.empty { padding: 32px; }
</style>
