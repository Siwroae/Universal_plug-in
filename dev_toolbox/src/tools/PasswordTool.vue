<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NCheckbox, NInputNumber, NSlider, useMessage } from "naive-ui";
import { copyWithToast } from "@/utils/clipboard";

const length = ref(16);
const upper = ref(true);
const lower = ref(true);
const digits = ref(true);
const symbols = ref(true);
const count = ref(5);
const list = ref<string[]>([]);
const message = useMessage();

const pool = computed(() =>
  `${upper.value ? "ABCDEFGHJKLMNPQRSTUVWXYZ" : ""}${lower.value ? "abcdefghijkmnopqrstuvwxyz" : ""}${digits.value ? "23456789" : ""}${symbols.value ? "!@#$%^&*-_=+" : ""}`,
);

function one() {
  const chars = pool.value;
  if (!chars) throw new Error("至少选择一类字符");
  const bytes = new Uint32Array(length.value);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (n) => chars[n % chars.length]).join("");
}

function generate() {
  try {
    list.value = Array.from({ length: count.value }, one);
  } catch (e) {
    message.error(e instanceof Error ? e.message : String(e));
  }
}

async function copy(text: string) {
  await copyWithToast(text, message);
}

async function copyAll() {
  await copyWithToast(list.value.join("\n"), message, "已复制全部");
}

generate();
</script>

<template>
  <div class="pass-page">
    <div class="panel panel-pad" style="display:flex;flex-direction:column;gap:12px">
      <label>长度 {{ length }} <NSlider v-model:value="length" :min="6" :max="64" /></label>
      <div class="toolbar">
        <NCheckbox v-model:checked="upper">大写</NCheckbox>
        <NCheckbox v-model:checked="lower">小写</NCheckbox>
        <NCheckbox v-model:checked="digits">数字</NCheckbox>
        <NCheckbox v-model:checked="symbols">符号</NCheckbox>
        <span>数量</span>
        <NInputNumber v-model:value="count" :min="1" :max="20" style="width:90px" />
        <NButton type="primary" @click="generate">生成</NButton>
        <NButton :disabled="!list.length" @click="copyAll">复制全部</NButton>
      </div>
      <p class="hint">已排除易混淆字符：0 / O / 1 / l / I</p>
    </div>
    <div class="panel panel-pad">
      <div v-for="item in list" :key="item" class="pass" @click="copy(item)" title="点击复制">{{ item }}</div>
    </div>
  </div>
</template>

<style scoped>
.pass-page { display: flex; flex-direction: column; gap: 12px; }
.pass {
  font-family: var(--mono);
  padding: 8px 0;
  cursor: pointer;
  border-bottom: 1px dashed var(--line);
}
.pass:hover { color: #b45309; }
</style>
