<script setup lang="ts">
import { ref } from "vue";
import { NButton, NInput, NSelect, useMessage } from "naive-ui";
import { formatKinship, kinshipQuery, type KinshipResult, type SpeakerSex } from "@/utils/kinship";
import { copyWithToast } from "@/utils/clipboard";

const text = ref("爸爸的妹妹的儿子");
const sex = ref<SpeakerSex>("any");
const result = ref<KinshipResult>(kinshipQuery(text.value, sex.value));
const message = useMessage();

const sexOptions = [
  { label: "不限", value: "any" },
  { label: "我是男", value: "male" },
  { label: "我是女", value: "female" },
];

function query() {
  result.value = kinshipQuery(text.value, sex.value);
}

async function copy() {
  if (!result.value.ok) return;
  await copyWithToast(formatKinship(result.value), message);
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <NInput v-model:value="text" placeholder="舅舅、堂哥，或爸爸的妹妹的儿子" @keyup.enter="query" />
      <NSelect v-model:value="sex" :options="sexOptions" style="width: 120px" />
      <NButton type="primary" @click="query">查询</NButton>
      <NButton :disabled="!result.ok" @click="copy">复制</NButton>
    </div>
    <p class="hint">可以写关系链，也可以直接写称呼。配偶那边的称呼（岳父、婆婆、大舅子）和自己的性别有关。</p>
    <div v-if="result.ok" class="panel panel-pad result">
      <p class="label">称呼</p>
      <template v-if="result.bySex">
        <p v-for="row in result.bySex" :key="'t-' + row.label" class="hit">{{ row.label }}：{{ row.titles.join("、") }}</p>
      </template>
      <p v-else class="hit">{{ result.titles.join("、") }}</p>
      <p class="label">关系</p>
      <template v-if="result.bySex">
        <p v-for="row in result.bySex" :key="'c-' + row.label" class="chain">{{ row.label }}：{{ row.chains.join("、") }}</p>
      </template>
      <p v-else class="chain">{{ result.chains.join("、") }}</p>
      <p v-if="result.note" class="note">{{ result.note }}</p>
    </div>
    <p v-else class="panel panel-pad miss">{{ result.error }}</p>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; }
.result { display: flex; flex-direction: column; gap: 6px; }
.label { margin: 8px 0 0; font-size: 13px; color: #64748b; }
.hit { font-size: 28px; font-weight: 700; margin: 0; }
.chain { margin: 0; font-size: 16px; line-height: 1.6; }
.note { margin: 4px 0 0; color: #64748b; font-size: 13px; }
.miss { margin: 0; color: #d03050; }
</style>
