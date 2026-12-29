<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NInputNumber, NSelect } from "naive-ui";

type Cat = "length" | "weight" | "temp" | "area" | "data";

const cat = ref<Cat>("length");
const value = ref(1);
const from = ref("m");
const to = ref("cm");

const catalogs: Record<Cat, { label: string; units: { id: string; label: string; toBase: number }[] }> = {
  length: {
    label: "长度",
    units: [
      { id: "m", label: "米 m", toBase: 1 },
      { id: "cm", label: "厘米 cm", toBase: 0.01 },
      { id: "mm", label: "毫米 mm", toBase: 0.001 },
      { id: "km", label: "千米 km", toBase: 1000 },
      { id: "in", label: "英寸 in", toBase: 0.0254 },
      { id: "ft", label: "英尺 ft", toBase: 0.3048 },
    ],
  },
  weight: {
    label: "重量",
    units: [
      { id: "kg", label: "千克 kg", toBase: 1 },
      { id: "g", label: "克 g", toBase: 0.001 },
      { id: "lb", label: "磅 lb", toBase: 0.453592 },
      { id: "oz", label: "盎司 oz", toBase: 0.0283495 },
    ],
  },
  temp: {
    label: "温度",
    units: [
      { id: "c", label: "摄氏 °C", toBase: 1 },
      { id: "f", label: "华氏 °F", toBase: 1 },
      { id: "k", label: "开尔文 K", toBase: 1 },
    ],
  },
  area: {
    label: "面积",
    units: [
      { id: "m2", label: "平方米", toBase: 1 },
      { id: "cm2", label: "平方厘米", toBase: 0.0001 },
      { id: "mu", label: "亩", toBase: 666.6667 },
      { id: "ha", label: "公顷", toBase: 10000 },
    ],
  },
  data: {
    label: "数据",
    units: [
      { id: "B", label: "字节 B", toBase: 1 },
      { id: "KB", label: "KB", toBase: 1024 },
      { id: "MB", label: "MB", toBase: 1024 ** 2 },
      { id: "GB", label: "GB", toBase: 1024 ** 3 },
      { id: "TB", label: "TB", toBase: 1024 ** 4 },
    ],
  },
};

const catOptions = Object.entries(catalogs).map(([value, c]) => ({ label: c.label, value }));
const unitOptions = computed(() => catalogs[cat.value].units.map((u) => ({ label: u.label, value: u.id })));

function toCelsius(v: number, unit: string) {
  if (unit === "c") return v;
  if (unit === "f") return (v - 32) * (5 / 9);
  if (unit === "k") return v - 273.15;
  return v;
}
function fromCelsius(c: number, unit: string) {
  if (unit === "c") return c;
  if (unit === "f") return c * (9 / 5) + 32;
  if (unit === "k") return c + 273.15;
  return c;
}

const result = computed(() => {
  if (cat.value === "temp") {
    return fromCelsius(toCelsius(value.value, from.value), to.value);
  }
  const units = catalogs[cat.value].units;
  const a = units.find((u) => u.id === from.value)?.toBase ?? 1;
  const b = units.find((u) => u.id === to.value)?.toBase ?? 1;
  return (value.value * a) / b;
});

function onCat() {
  from.value = catalogs[cat.value].units[0]!.id;
  to.value = catalogs[cat.value].units[1]?.id || from.value;
}

function swap() {
  const t = from.value;
  from.value = to.value;
  to.value = t;
}
</script>

<template>
  <div class="unit-life">
    <div class="toolbar">
      <NSelect v-model:value="cat" :options="catOptions" style="width: 120px" @update:value="onCat" />
      <NInputNumber v-model:value="value" :step="1" style="width: 140px" />
      <NSelect v-model:value="from" :options="unitOptions" style="width: 140px" />
      <NButton @click="swap">⇄</NButton>
      <NSelect v-model:value="to" :options="unitOptions" style="width: 140px" />
    </div>
    <div class="panel panel-pad result">
      <strong class="mono">{{ Number(result.toPrecision(10)) }}</strong>
      <span class="hint">{{ unitOptions.find((u) => u.value === to)?.label }}</span>
    </div>
  </div>
</template>

<style scoped>
.unit-life { display: flex; flex-direction: column; gap: 12px; }
.result { display: flex; align-items: baseline; gap: 10px; }
.result strong { font-size: 28px; }
</style>
