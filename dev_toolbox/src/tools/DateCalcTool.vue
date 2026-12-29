<script setup lang="ts">
import { computed, ref } from "vue";
import { NDatePicker, NInputNumber } from "naive-ui";

const start = ref<number | null>(Date.now() - 86400000 * 30);
const end = ref<number | null>(Date.now());
const birthday = ref<number | null>(new Date(1995, 0, 1).getTime());
const base = ref<number | null>(Date.now());
const offset = ref(7);

function dayStart(ts: number) {
  const d = new Date(ts);
  d.setHours(0, 0, 0, 0);
  return d;
}

function fmt(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

const diffText = computed(() => {
  if (!start.value || !end.value) return "请选择两个日期";
  const a = dayStart(start.value).getTime();
  const b = dayStart(end.value).getTime();
  const days = Math.round((b - a) / 86400000);
  const abs = Math.abs(days);
  return days === 0 ? "同一天" : days > 0 ? `结束日比开始日晚 ${abs} 天` : `结束日比开始日早 ${abs} 天`;
});

const ageText = computed(() => {
  if (!birthday.value) return "请选择生日";
  const born = dayStart(birthday.value);
  const now = dayStart(Date.now());
  if (born > now) return "生日晚于今天";
  let years = now.getFullYear() - born.getFullYear();
  let months = now.getMonth() - born.getMonth();
  let days = now.getDate() - born.getDate();
  if (days < 0) {
    months -= 1;
    const prev = new Date(now.getFullYear(), now.getMonth(), 0).getDate();
    days += prev;
  }
  if (months < 0) {
    years -= 1;
    months += 12;
  }
  return `${years} 岁 ${months} 个月 ${days} 天`;
});

const shifted = computed(() => {
  if (!base.value) return "请选择日期";
  const d = dayStart(base.value);
  d.setDate(d.getDate() + Number(offset.value || 0));
  return fmt(d);
});

function workdays(a: Date, b: Date) {
  const startDay = a <= b ? a : b;
  const endDay = a <= b ? b : a;
  let count = 0;
  const cur = new Date(startDay);
  while (cur < endDay) {
    const day = cur.getDay();
    if (day !== 0 && day !== 6) count += 1;
    cur.setDate(cur.getDate() + 1);
  }
  return count;
}

const workText = computed(() => {
  if (!start.value || !end.value) return "请选择两个日期";
  const n = workdays(dayStart(start.value), dayStart(end.value));
  return `${n} 个工作日（不含法定节假日，区间不含结束日当天）`;
});
</script>

<template>
  <div class="page">
    <section class="panel panel-pad block">
      <h3>相差天数</h3>
      <div class="row">
        <NDatePicker v-model:value="start" type="date" />
        <span class="hint">到</span>
        <NDatePicker v-model:value="end" type="date" />
      </div>
      <p class="result">{{ diffText }}</p>
    </section>
    <section class="panel panel-pad block">
      <h3>年龄</h3>
      <NDatePicker v-model:value="birthday" type="date" />
      <p class="result">{{ ageText }}</p>
    </section>
    <section class="panel panel-pad block">
      <h3>日期加减</h3>
      <div class="row">
        <NDatePicker v-model:value="base" type="date" />
        <NInputNumber v-model:value="offset" style="width:140px" />
        <span class="hint">天（负数表示往前）</span>
      </div>
      <p class="result">{{ shifted }}</p>
    </section>
    <section class="panel panel-pad block">
      <h3>工作日</h3>
      <p class="hint">使用上方两个日期，只跳过周六和周日，不含法定节假日。</p>
      <p class="result">{{ workText }}</p>
    </section>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; }
.block h3 { margin: 0 0 10px; font-size: 16px; }
.row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.result { margin: 12px 0 0; font-size: 18px; font-weight: 650; }
</style>
