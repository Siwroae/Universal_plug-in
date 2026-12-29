<script setup lang="ts">
import { useMessage } from "naive-ui";
import { gradients } from "@/data/frontend";
import { copyText } from "@/utils/clipboard";

const message = useMessage();
async function copy(css: string) {
  const ok = await copyText(`background: ${css};`);
  message[ok ? "success" : "error"](ok ? "已复制 CSS" : "复制失败");
}
</script>

<template>
  <div class="page tool-grid">
    <button
      v-for="g in gradients"
      :key="g.name"
      type="button"
      class="card"
      :style="{ background: g.css }"
      @click="copy(g.css)"
    >
      <span class="name">{{ g.name }}</span>
      <code class="mono">点击复制</code>
    </button>
  </div>
</template>

<style scoped>
.card {
  min-height: 120px;
  border: 0;
  border-radius: 14px;
  padding: 14px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  align-items: flex-start;
  cursor: pointer;
  color: #fff;
  text-shadow: 0 1px 2px rgba(0,0,0,.35);
  box-shadow: var(--shadow);
}
.name { font-size: 16px; font-weight: 600; }
code { font-size: 11px; opacity: .9; }
</style>
