<script setup lang="ts">
import { ref } from "vue";
import { NButton, NInput } from "naive-ui";
import DualPane from "@/components/DualPane.vue";
import { processList } from "@/utils/office";

const SAMPLE = `香蕉
苹果
香蕉
橙子`;
const left = ref(SAMPLE);
const right = ref("");
const affix = ref("- ");

function run(action: Parameters<typeof processList>[1]) {
  right.value = processList(left.value, action, affix.value);
}
</script>

<template>
  <DualPane
    v-model:left="left"
    v-model:right="right"
    left-label="列表"
    right-label="结果"
    :sample-left="SAMPLE"
    download-name="list.txt"
    right-readonly
  >
    <template #actions>
      <NButton @click="run('dedupe')">去重</NButton>
      <NButton @click="run('sortAsc')">升序</NButton>
      <NButton @click="run('sortDesc')">降序</NButton>
      <NButton @click="run('number')">编号</NButton>
      <NButton @click="run('commaToLines')">逗号→行</NButton>
      <NButton @click="run('linesToComma')">行→逗号</NButton>
      <NInput v-model:value="affix" placeholder="前后缀" style="width: 100px" />
      <NButton @click="run('prefix')">加前缀</NButton>
      <NButton @click="run('suffix')">加后缀</NButton>
    </template>
  </DualPane>
</template>
