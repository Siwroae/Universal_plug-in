<script setup lang="ts">
import { ref } from "vue";
import { NButton, NCheckbox, NInputNumber, useMessage } from "naive-ui";
import { copyWithToast } from "@/utils/clipboard";

const count = ref(10);
const noHyphen = ref(false);
const upper = ref(false);
const list = ref<string[]>([]);
const message = useMessage();

function formatId(id: string) {
  let out = id;
  if (noHyphen.value) out = out.replace(/-/g, "");
  if (upper.value) out = out.toUpperCase();
  return out;
}

function generate() {
  list.value = Array.from({ length: count.value }, () => formatId(crypto.randomUUID()));
}

async function copyOne(id: string) {
  await copyWithToast(id, message);
}

async function copyAll() {
  await copyWithToast(list.value.join("\n"), message, "已复制全部");
}

generate();
</script>

<template>
  <div class="uuid-page">
    <div class="toolbar">
      <NInputNumber v-model:value="count" :min="1" :max="200" style="width: 110px" />
      <NCheckbox v-model:checked="noHyphen">去连字符</NCheckbox>
      <NCheckbox v-model:checked="upper">大写</NCheckbox>
      <NButton type="primary" @click="generate">生成 UUID v4</NButton>
      <NButton @click="copyAll" :disabled="!list.length">复制全部</NButton>
    </div>
    <div class="panel panel-pad mono">
      <div v-for="id in list" :key="id" class="row" @click="copyOne(id)" title="点击复制">{{ id }}</div>
    </div>
    <p class="hint">点击单行即可复制</p>
  </div>
</template>

<style scoped>
.uuid-page { display: flex; flex-direction: column; gap: 12px; }
.row {
  padding: 6px 0;
  cursor: pointer;
  border-bottom: 1px dashed var(--line);
}
.row:hover { color: #b45309; }
</style>
