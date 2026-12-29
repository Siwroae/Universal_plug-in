<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { NButton, NDatePicker, NInput } from "naive-ui";
import { persistGet, persistSet } from "../utils/persist";

interface Item { id: string; title: string; date: number }

const KEY = "devtoolbox.countdowns";

function load(): Item[] {
  try {
    const raw = persistGet(KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

const items = ref<Item[]>(load());
const title = ref("");
const date = ref<number | null>(Date.now() + 86400000 * 7);

watch(items, (v) => persistSet(KEY, JSON.stringify(v)), { deep: true });

function add() {
  if (!title.value.trim() || !date.value) return;
  items.value = [{ id: String(Date.now()), title: title.value.trim(), date: date.value }, ...items.value];
  title.value = "";
}

function remove(id: string) {
  items.value = items.value.filter((i) => i.id !== id);
}

function daysLeft(ts: number) {
  const d = Math.ceil((new Date(ts).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 86400000);
  if (d > 0) return `还有 ${d} 天`;
  if (d === 0) return "就是今天";
  return `已过 ${-d} 天`;
}

const sorted = computed(() => [...items.value].sort((a, b) => a.date - b.date));
</script>

<template>
  <div class="cd-page">
    <div class="toolbar">
      <NInput v-model:value="title" placeholder="纪念日名称" style="max-width: 220px" />
      <NDatePicker v-model:value="date" type="date" />
      <NButton type="primary" @click="add">添加</NButton>
    </div>
    <div class="list">
      <div v-for="item in sorted" :key="item.id" class="panel panel-pad row">
        <div>
          <strong>{{ item.title }}</strong>
          <p class="hint">{{ new Date(item.date).toLocaleDateString() }} · {{ daysLeft(item.date) }}</p>
        </div>
        <NButton text type="error" @click="remove(item.id)">删除</NButton>
      </div>
      <p v-if="!sorted.length" class="hint">还没有倒数日，添加一个吧</p>
    </div>
  </div>
</template>

<style scoped>
.cd-page { display: flex; flex-direction: column; gap: 12px; }
.list { display: flex; flex-direction: column; gap: 8px; }
.row { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.row p { margin: 4px 0 0; }
</style>
