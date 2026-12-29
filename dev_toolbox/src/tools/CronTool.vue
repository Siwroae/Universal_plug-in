<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NInput, useMessage } from "naive-ui";
import { cronPresets, describeCron, joinCron, nextCronDates, type CronParts } from "@/utils/cron";
import { copyWithToast } from "@/utils/clipboard";

const parts = ref<CronParts>({ minute: "0", hour: "9", day: "*", month: "*", weekday: "1-5" });
const expr = computed({
  get: () => joinCron(parts.value),
  set: (v: string) => {
    const segs = v.trim().split(/\s+/);
    if (segs.length === 5) {
      parts.value = { minute: segs[0], hour: segs[1], day: segs[2], month: segs[3], weekday: segs[4] };
    }
  },
});

const nexts = computed(() => {
  try {
    return { ok: true as const, dates: nextCronDates(expr.value, 8) };
  } catch (e) {
    return { ok: false as const, message: e instanceof Error ? e.message : String(e) };
  }
});

const meaning = computed(() => describeCron(expr.value));
const message = useMessage();

function fmt(d: Date) {
  return d.toLocaleString("zh-CN", { hour12: false });
}
</script>

<template>
  <div class="cron-page">
    <div class="panel panel-pad cron-fields">
      <label>分 <NInput v-model:value="parts.minute" /></label>
      <label>时 <NInput v-model:value="parts.hour" /></label>
      <label>日 <NInput v-model:value="parts.day" /></label>
      <label>月 <NInput v-model:value="parts.month" /></label>
      <label>周 <NInput v-model:value="parts.weekday" /></label>
    </div>
    <div class="toolbar">
      <NInput v-model:value="expr" class="mono" style="flex:1; min-width: 200px" />
      <NButton type="primary" @click="copyWithToast(expr, message)">复制表达式</NButton>
    </div>
    <p class="hint">{{ meaning }}</p>
    <div class="toolbar">
      <NButton v-for="p in cronPresets" :key="p.name" size="small" @click="expr = p.expr">{{ p.name }}</NButton>
    </div>
    <div class="panel panel-pad">
      <p v-if="!nexts.ok" class="err">{{ nexts.message }}</p>
      <template v-else>
        <p class="hint">接下来 {{ nexts.dates.length }} 次执行（本地时区）</p>
        <ol>
          <li v-for="d in nexts.dates" :key="d.getTime()">{{ fmt(d) }}</li>
        </ol>
      </template>
    </div>
  </div>
</template>

<style scoped>
.cron-page { display: flex; flex-direction: column; gap: 12px; }
.cron-fields { display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; }
@media (max-width: 800px) { .cron-fields { grid-template-columns: 1fr 1fr; } }
</style>
