<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { NButton, NInputNumber, NPagination, NSelect } from "naive-ui";

type ScheduleRow = { i: number; pay: number; interest: number; principal: number; left: number };

const PAGE_SIZES = [12, 24, 60, 120];

const amount = ref(1000000);
const years = ref(30);
const rate = ref(3.1);
const mode = ref<"epi" | "ep">("epi");
const page = ref(1);
const pageSize = ref(12);
const viewAll = ref(false);
const pageSizeOptions = PAGE_SIZES.map((size) => ({ label: `${size} 期/页`, value: size }));
const options = [
  { label: "等额本息", value: "epi" },
  { label: "等额本金", value: "ep" },
];

function money(n: number) {
  return n.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

const result = computed(() => {
  const principal = Math.max(0, amount.value || 0);
  const n = Math.max(1, Math.round((years.value || 1) * 12));
  const r = Math.max(0, (rate.value || 0) / 100 / 12);
  const rows: ScheduleRow[] = [];
  let totalPay = 0;
  let totalInterest = 0;
  if (mode.value === "epi") {
    const pay = r === 0 ? principal / n : (principal * r * (1 + r) ** n) / ((1 + r) ** n - 1);
    let left = principal;
    for (let i = 1; i <= n; i++) {
      const interest = left * r;
      const part = pay - interest;
      left = Math.max(0, left - part);
      rows.push({ i, pay, interest, principal: part, left });
      totalPay += pay;
      totalInterest += interest;
    }
    return { monthly: pay, totalPay, totalInterest, rows, n };
  }
  const part = principal / n;
  let left = principal;
  let first = 0;
  for (let i = 1; i <= n; i++) {
    const interest = left * r;
    const pay = part + interest;
    left = Math.max(0, left - part);
    if (i === 1) first = pay;
    rows.push({ i, pay, interest, principal: part, left });
    totalPay += pay;
    totalInterest += interest;
  }
  return { monthly: first, totalPay, totalInterest, rows, n };
});

const pageCount = computed(() => {
  if (viewAll.value) return 1;
  return Math.max(1, Math.ceil(result.value.rows.length / pageSize.value) || 1);
});

watch([amount, years, rate, mode], () => {
  page.value = 1;
});

watch(pageCount, (count) => {
  if (page.value > count) page.value = count;
});

const pagedRows = computed(() => {
  if (viewAll.value) return result.value.rows;
  const start = (page.value - 1) * pageSize.value;
  return result.value.rows.slice(start, start + pageSize.value);
});

const rangeLabel = computed(() => {
  const total = result.value.rows.length;
  if (!total) return "共 0 期";
  if (viewAll.value) return `共 ${total} 期，已展开全部`;
  const start = (page.value - 1) * pageSize.value + 1;
  const end = Math.min(total, page.value * pageSize.value);
  return `共 ${total} 期，当前第 ${start}–${end} 期`;
});

function toggleAll() {
  viewAll.value = !viewAll.value;
  page.value = 1;
}
</script>

<template>
  <div class="page">
    <div class="panel panel-pad form">
      <label>贷款金额（元）<NInputNumber v-model:value="amount" :min="0" :step="10000" /></label>
      <label>年限<NInputNumber v-model:value="years" :min="1" :max="40" /></label>
      <label>年利率（%）<NInputNumber v-model:value="rate" :min="0" :step="0.1" /></label>
      <label>还款方式<NSelect v-model:value="mode" :options="options" /></label>
    </div>
    <div class="panel panel-pad">
      <p>{{ mode === "epi" ? "每月月供" : "首月月供" }} <strong>{{ money(result.monthly) }}</strong> 元</p>
      <p>还款总额 <strong>{{ money(result.totalPay) }}</strong> 元，总利息 <strong>{{ money(result.totalInterest) }}</strong> 元</p>
      <p class="hint">{{ rangeLabel }}</p>
      <div class="schedule">
        <table>
          <thead>
            <tr><th>期数</th><th>月供</th><th>本金</th><th>利息</th><th>剩余本金</th></tr>
          </thead>
          <tbody>
            <tr v-for="row in pagedRows" :key="row.i">
              <td>{{ row.i }}</td>
              <td>{{ money(row.pay) }}</td>
              <td>{{ money(row.principal) }}</td>
              <td>{{ money(row.interest) }}</td>
              <td>{{ money(row.left) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="pager">
        <NButton quaternary size="small" @click="toggleAll">
          {{ viewAll ? "改为分页" : "一次看完全部" }}
        </NButton>
        <NPagination
          v-if="!viewAll"
          v-model:page="page"
          v-model:page-size="pageSize"
          :item-count="result.rows.length"
          :page-sizes="pageSizeOptions"
          show-size-picker
          show-quick-jumper
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; }
.form { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
label { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--muted); }
p { margin: 8px 0; }
.hint { color: var(--muted); font-size: 13px; }
.schedule { width: 100%; overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 8px; }
th, td { text-align: right; padding: 6px 8px; border-bottom: 1px solid var(--line); }
th:first-child, td:first-child { text-align: left; }
.pager {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}
</style>
