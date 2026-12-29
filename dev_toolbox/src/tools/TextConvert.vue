<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton } from "naive-ui";
import { pinyin } from "pinyin-pro";
import DualPane from "@/components/DualPane.vue";
import {
  numberToRmb,
  titleCase,
  toCamel,
  toFullWidth,
  toHalfWidth,
  toKebab,
  toPascal,
  toSimplified,
  toSnake,
  toTraditional,
} from "@/utils/convert";

const props = defineProps<{ mode: "rmb" | "case" | "width" | "pinyin" | "zh" }>();
const left = ref(props.mode === "rmb" ? "12345.67" : props.mode === "case" ? "hello_dev toolbox" : "码工箱在线工具");
const right = ref("");
const error = ref("");

function run(fn: () => string) {
  try {
    error.value = "";
    right.value = fn();
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e);
  }
}

const actions = computed(() => {
  if (props.mode === "rmb") return [{
    label: "转大写",
    fn: () => {
      const raw = left.value.trim();
      if (!raw) throw new Error("请输入金额");
      const n = Number(raw);
      if (!Number.isFinite(n)) throw new Error("请输入有效数字");
      return numberToRmb(n);
    },
  }];
  if (props.mode === "width") return [
    { label: "转全角", fn: () => toFullWidth(left.value) },
    { label: "转半角", fn: () => toHalfWidth(left.value) },
  ];
  if (props.mode === "zh") return [
    { label: "简 → 繁", fn: () => toTraditional(left.value) },
    { label: "繁 → 简", fn: () => toSimplified(left.value) },
  ];
  if (props.mode === "pinyin") return [
    { label: "带声调", fn: () => pinyin(left.value, { toneType: "symbol" }) },
    { label: "数字声调", fn: () => pinyin(left.value, { toneType: "num" }) },
    { label: "无声调", fn: () => pinyin(left.value, { toneType: "none" }) },
    { label: "首字母", fn: () => pinyin(left.value, { pattern: "first", toneType: "none" }) },
  ];
  return [
    { label: "全大写", fn: () => left.value.toUpperCase() },
    { label: "全小写", fn: () => left.value.toLowerCase() },
    { label: "标题", fn: () => titleCase(left.value) },
    { label: "驼峰", fn: () => toCamel(left.value) },
    { label: "帕斯卡", fn: () => toPascal(left.value) },
    { label: "蛇形", fn: () => toSnake(left.value) },
    { label: "短横", fn: () => toKebab(left.value) },
  ];
});
</script>

<template>
  <DualPane
    v-model:left="left"
    v-model:right="right"
    :status="error"
    status-type="err"
    download-name="convert.txt"
  >
    <template #actions>
      <NButton v-for="item in actions" :key="item.label" @click="run(item.fn)">{{ item.label }}</NButton>
    </template>
  </DualPane>
</template>
