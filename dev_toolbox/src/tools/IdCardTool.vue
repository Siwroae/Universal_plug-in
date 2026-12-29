<script setup lang="ts">
import { ref } from "vue";
import { NButton, NInput } from "naive-ui";
import { parseIdCard, type IdInfo } from "@/utils/idcard";

const text = ref("");
const info = ref<IdInfo | null>(null);

function run() {
  info.value = parseIdCard(text.value);
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <NInput v-model:value="text" placeholder="18 位身份证号" maxlength="18" @keyup.enter="run" />
      <NButton type="primary" @click="run">解析</NButton>
    </div>
    <p class="hint">只在本机校验，不会上传。地区精确到地级，未收录的区县仍显示省份。</p>
    <div v-if="info" class="panel panel-pad">
      <p :class="info.valid ? 'ok' : 'err'">{{ info.message }}</p>
      <p v-if="info.birthday">出生日期：{{ info.birthday }}</p>
      <p v-if="info.gender">性别：{{ info.gender }}</p>
      <p v-if="info.region">地区：{{ info.region }}</p>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; }
.ok { color: #15803d; font-weight: 650; }
.err { color: #d03050; font-weight: 650; }
</style>
