<script setup lang="ts">
import { computed, ref } from "vue";
import { NInputNumber } from "naive-ui";

const salary = ref(15000);
const months = ref(1);
const social = ref(2000);
const special = ref(0);

const BRACKETS = [
  { limit: 36000, rate: 0.03, quick: 0 },
  { limit: 144000, rate: 0.1, quick: 2520 },
  { limit: 300000, rate: 0.2, quick: 16920 },
  { limit: 420000, rate: 0.25, quick: 31920 },
  { limit: 660000, rate: 0.3, quick: 52920 },
  { limit: 960000, rate: 0.35, quick: 85920 },
  { limit: Infinity, rate: 0.45, quick: 181920 },
];

function taxOf(taxable: number) {
  const base = Math.max(0, taxable);
  const hit = BRACKETS.find((b) => base <= b.limit) || BRACKETS[BRACKETS.length - 1]!;
  return Math.max(0, base * hit.rate - hit.quick);
}

function money(n: number) {
  return n.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

const result = computed(() => {
  const m = Math.min(12, Math.max(1, Math.round(months.value || 1)));
  const income = Math.max(0, salary.value || 0);
  const ins = Math.max(0, social.value || 0);
  const extra = Math.max(0, special.value || 0);
  const taxable = (n: number) => income * n - 5000 * n - ins * n - extra * n;
  const cumulative = taxOf(taxable(m));
  const previous = m > 1 ? taxOf(taxable(m - 1)) : 0;
  const monthTax = Math.max(0, cumulative - previous);
  const net = income - ins - monthTax;
  const rate = BRACKETS.find((b) => Math.max(0, taxable(m)) <= b.limit)?.rate || 0.45;
  return { m, cumulative, monthTax, net, rate, taxable: Math.max(0, taxable(m)) };
});
</script>

<template>
  <div class="page">
    <div class="panel panel-pad form">
      <label>月收入（元）<NInputNumber v-model:value="salary" :min="0" :step="100" /></label>
      <label>本月是第几个月<NInputNumber v-model:value="months" :min="1" :max="12" /></label>
      <label>每月社保公积金（元）<NInputNumber v-model:value="social" :min="0" :step="100" /></label>
      <label>每月专项附加扣除（元）<NInputNumber v-model:value="special" :min="0" :step="100" /></label>
    </div>
    <div class="panel panel-pad">
      <p>累计应纳税所得额 <strong>{{ money(result.taxable) }}</strong> 元，适用税率 {{ Math.round(result.rate * 100) }}%</p>
      <p>累计已预扣税额 <strong>{{ money(result.cumulative) }}</strong> 元</p>
      <p>本月应预扣税额 <strong>{{ money(result.monthTax) }}</strong> 元</p>
      <p>本月税后收入 <strong>{{ money(result.net) }}</strong> 元（已扣社保公积金与本月个税）</p>
      <p class="hint">按工资薪金累计预扣法，起征点每月 5000 元。结果仅供估算，以税务机关为准。</p>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; }
.form { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }
label { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--muted); }
p { margin: 8px 0; }
</style>
