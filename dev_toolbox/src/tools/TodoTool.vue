<script setup lang="ts">
import { ref, watch } from "vue";
import { NButton, NCheckbox, NInput } from "naive-ui";
import { persistGet, persistSet } from "../utils/persist";

interface Todo { id: string; text: string; done: boolean; pinned: boolean }

const KEY = "devtoolbox.todos";

function load(): Todo[] {
  try {
    const raw = persistGet(KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

const list = ref<Todo[]>(load());
const text = ref("");

watch(list, (v) => persistSet(KEY, JSON.stringify(v)), { deep: true });

function add() {
  if (!text.value.trim()) return;
  list.value = [{ id: String(Date.now()), text: text.value.trim(), done: false, pinned: false }, ...list.value];
  text.value = "";
}

function remove(id: string) {
  list.value = list.value.filter((t) => t.id !== id);
}

function togglePin(item: Todo) {
  item.pinned = !item.pinned;
}

const visible = () =>
  [...list.value].sort((a, b) => Number(b.pinned) - Number(a.pinned) || Number(a.done) - Number(b.done));
</script>

<template>
  <div class="todo-page">
    <div class="toolbar">
      <NInput v-model:value="text" placeholder="新待办" @keyup.enter="add" style="flex:1" />
      <NButton type="primary" @click="add">添加</NButton>
    </div>
    <div class="list">
      <div v-for="item in visible()" :key="item.id" class="panel panel-pad row" :class="{ done: item.done }">
        <NCheckbox v-model:checked="item.done" />
        <span class="txt">{{ item.text }}</span>
        <NButton text size="tiny" @click="togglePin(item)">{{ item.pinned ? "取消置顶" : "置顶" }}</NButton>
        <NButton text type="error" size="tiny" @click="remove(item.id)">删</NButton>
      </div>
      <p v-if="!list.length" class="hint">本地待办，不会同步到云端</p>
    </div>
  </div>
</template>

<style scoped>
.todo-page { display: flex; flex-direction: column; gap: 12px; }
.list { display: flex; flex-direction: column; gap: 8px; }
.row { display: flex; align-items: center; gap: 10px; }
.txt { flex: 1; }
.done .txt { text-decoration: line-through; color: var(--muted); }
</style>
