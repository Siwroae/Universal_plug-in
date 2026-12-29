<script setup lang="ts">
import { computed, ref } from "vue";
import { NEmpty, NInput, useMessage } from "naive-ui";
import { httpStatuses } from "@/data/tables";
import { copyWithToast } from "@/utils/clipboard";

const q = ref("");
const message = useMessage();
const rows = computed(() => {
  const s = q.value.trim().toLowerCase();
  if (!s) return httpStatuses;
  return httpStatuses.filter((r) => `${r.code} ${r.name} ${r.desc}`.toLowerCase().includes(s));
});

async function copyRow(row: (typeof httpStatuses)[number]) {
  await copyWithToast(`${row.code} ${row.name}`, message);
}
</script>

<template>
  <div class="http-page">
    <NInput v-model:value="q" placeholder="搜索 404 / Unauthorized / 超时" clearable />
    <div class="panel">
      <table v-if="rows.length" class="ref">
        <thead><tr><th>状态码</th><th>名称</th><th>说明</th></tr></thead>
        <tbody>
          <tr v-for="row in rows" :key="row.code" class="click" title="点击复制" @click="copyRow(row)">
            <td class="mono">{{ row.code }}</td>
            <td>{{ row.name }}</td>
            <td>{{ row.desc }}</td>
          </tr>
        </tbody>
      </table>
      <div v-else class="empty"><NEmpty description="没有匹配的状态码" /></div>
    </div>
  </div>
</template>

<style scoped>
.http-page { display: flex; flex-direction: column; gap: 12px; }
.ref { width: 100%; border-collapse: collapse; }
th, td { text-align: left; padding: 10px 14px; border-bottom: 1px solid var(--line); }
th { color: var(--muted); font-size: 12px; }
.click { cursor: pointer; }
.click:hover { background: rgba(232, 163, 23, 0.08); }
.empty { padding: 32px; }
</style>
