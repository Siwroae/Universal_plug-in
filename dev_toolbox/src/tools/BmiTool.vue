<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NInputNumber, useMessage } from "naive-ui";
import { copyWithToast } from "@/utils/clipboard";

const height = ref(170);
const weight = ref(65);
const message = useMessage();

const result = computed(() => {
  const h = (height.value || 0) / 100;
  const w = weight.value || 0;
  if (h <= 0 || w <= 0) return null;
  const bmi = w / (h * h);
  let level = "肥胖";
  if (bmi < 18.5) level = "偏瘦";
  else if (bmi < 24) level = "正常";
  else if (bmi < 28) level = "超重";
  const low = 18.5 * h * h;
  const high = 23.9 * h * h;
  return { bmi, level, low, high };
});

async function copy() {
  if (!result.value) return;
  await copyWithToast(
    `身高 ${height.value} cm，体重 ${weight.value} kg，BMI ${result.value.bmi.toFixed(1)}，${result.value.level}`,
    message,
  );
}
</script>

<template>
  <div class="page">
    <div class="panel panel-pad form">
      <label>身高（cm）<NInputNumber v-model:value="height" :min="50" :max="250" /></label>
      <label>体重（kg）<NInputNumber v-model:value="weight" :min="20" :max="300" :step="0.1" /></label>
      <NButton type="primary" :disabled="!result" @click="copy">复制结果</NButton>
    </div>
    <div v-if="result" class="panel panel-pad">
      <p class="score">{{ result.bmi.toFixed(1) }}</p>
      <p>分级：<strong>{{ result.level }}</strong></p>
      <p class="hint">按中国成人标准：偏瘦 &lt; 18.5，正常 18.5–23.9，超重 24–27.9，肥胖 ≥ 28。</p>
      <p class="hint">该身高正常体重约 {{ result.low.toFixed(1) }}–{{ result.high.toFixed(1) }} kg。</p>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; }
.form { display: flex; flex-wrap: wrap; align-items: flex-end; gap: 12px; }
label { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--muted); }
.score { margin: 0; font-size: 42px; font-weight: 700; letter-spacing: -0.04em; }
</style>
