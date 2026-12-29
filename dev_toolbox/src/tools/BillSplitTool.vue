<script setup lang="ts">
import { computed, ref } from "vue";
import { NInputNumber } from "naive-ui";

const total = ref(256);
const people = ref(3);
const tip = ref(0);
const a = ref(80);
const b = ref(200);
const base = ref(100);
const percent = ref(15);

function money(n: number) {
  return n.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

const split = computed(() => {
  const n = Math.max(1, Math.round(people.value || 1));
  const grand = Math.max(0, total.value || 0) * (1 + Math.max(0, tip.value || 0) / 100);
  const cents = Math.round(grand * 100);
  const baseCents = Math.floor(cents / n);
  const extra = cents - baseCents * n;
  const shares = Array.from({ length: n }, (_, i) => (baseCents + (i < extra ? 1 : 0)) / 100);
  return { grand, shares };
});

const ratio = computed(() => {
  if (!b.value) return "除数不能为 0";
  return `${a.value} 是 ${b.value} 的 ${((a.value / b.value) * 100).toFixed(2)}%`;
});

const changed = computed(() => base.value * (1 + (percent.value || 0) / 100));
</script>

<template>
  <div class="page">
    <section class="panel panel-pad block">
      <h3>AA 分账</h3>
      <div class="form">
        <label>总金额（元）<NInputNumber v-model:value="total" :min="0" /></label>
        <label>人数<NInputNumber v-model:value="people" :min="1" :max="100" /></label>
        <label>小费（%）<NInputNumber v-model:value="tip" :min="0" :max="100" /></label>
      </div>
      <p>含小费合计 <strong>{{ money(split.grand) }}</strong> 元</p>
      <ul>
        <li v-for="(share, i) in split.shares" :key="i">第 {{ i + 1 }} 人 {{ money(share) }} 元</li>
      </ul>
      <p class="hint">除不尽的分位差额从第 1 人起每人多 0.01 元。</p>
    </section>
    <section class="panel panel-pad block">
      <h3>百分比</h3>
      <div class="form">
        <label>A<NInputNumber v-model:value="a" /></label>
        <label>B<NInputNumber v-model:value="b" /></label>
      </div>
      <p>{{ ratio }}</p>
      <div class="form">
        <label>基数<NInputNumber v-model:value="base" /></label>
        <label>增减（%）<NInputNumber v-model:value="percent" /></label>
      </div>
      <p>结果 <strong>{{ changed.toFixed(2) }}</strong>（负数表示减少）</p>
    </section>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; }
.block h3 { margin: 0 0 10px; }
.form { display: flex; flex-wrap: wrap; gap: 12px; }
label { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--muted); min-width: 140px; }
ul { margin: 8px 0; padding-left: 18px; }
</style>
