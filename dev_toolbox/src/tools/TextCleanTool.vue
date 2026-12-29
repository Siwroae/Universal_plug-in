<script setup lang="ts">
import { ref } from "vue";
import { NButton, NCheckbox } from "naive-ui";
import DualPane from "@/components/DualPane.vue";
import { cleanText } from "@/utils/office";

const SAMPLE = `  hello  

world  
hello
  码工箱  `;
const left = ref(SAMPLE);
const right = ref("");
const trimLines = ref(true);
const dropEmpty = ref(true);
const dedupe = ref(true);
const collapseSpace = ref(false);

function run() {
  right.value = cleanText(left.value, {
    trimLines: trimLines.value,
    dropEmpty: dropEmpty.value,
    dedupe: dedupe.value,
    collapseSpace: collapseSpace.value,
  });
}
</script>

<template>
  <DualPane
    v-model:left="left"
    v-model:right="right"
    left-label="原文"
    right-label="清洗结果"
    :sample-left="SAMPLE"
    download-name="cleaned.txt"
    right-readonly
  >
    <template #actions>
      <NCheckbox v-model:checked="trimLines">去首尾空格</NCheckbox>
      <NCheckbox v-model:checked="dropEmpty">去空行</NCheckbox>
      <NCheckbox v-model:checked="dedupe">去重行</NCheckbox>
      <NCheckbox v-model:checked="collapseSpace">合并空白</NCheckbox>
      <NButton type="primary" @click="run">清洗</NButton>
    </template>
  </DualPane>
</template>
