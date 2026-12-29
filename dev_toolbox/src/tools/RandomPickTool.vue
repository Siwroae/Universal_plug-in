<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NInput } from "naive-ui";

const raw = ref("火锅\n烧烤\n麻辣烫\n盖浇饭\n自己做");
const result = ref("");
const spinning = ref(false);

const options = computed(() =>
  raw.value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean),
);

function draw() {
  if (!options.value.length) {
    result.value = "请先填写选项";
    return;
  }
  spinning.value = true;
  let n = 0;
  const timer = window.setInterval(() => {
    result.value = options.value[Math.floor(Math.random() * options.value.length)]!;
    n++;
    if (n > 12) {
      window.clearInterval(timer);
      spinning.value = false;
      result.value = options.value[Math.floor(Math.random() * options.value.length)]!;
    }
  }, 80);
}
</script>

<template>
  <div class="rand-page">
    <p class="hint">每行一个选项，点击抽取（本地随机）</p>
    <NInput v-model:value="raw" type="textarea" :autosize="{ minRows: 6, maxRows: 12 }" />
    <NButton type="primary" :loading="spinning" @click="draw">抽一个</NButton>
    <div class="panel panel-pad result">
      <strong>{{ result || "…" }}</strong>
    </div>
  </div>
</template>

<style scoped>
.rand-page { display: flex; flex-direction: column; gap: 12px; max-width: 480px; }
.result { text-align: center; min-height: 80px; display: grid; place-items: center; }
.result strong { font-size: 28px; }
</style>
