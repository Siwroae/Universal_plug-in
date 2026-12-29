<script setup lang="ts">
import { useMessage } from "naive-ui";
import { colorSchemes } from "@/data/frontend";
import { copyText } from "@/utils/clipboard";

const message = useMessage();
async function copy(hex: string) {
  const ok = await copyText(hex);
  message[ok ? "success" : "error"](ok ? `已复制 ${hex}` : "复制失败");
}
async function copyAll(colors: string[]) {
  const ok = await copyText(colors.join(", "));
  message[ok ? "success" : "error"](ok ? "已复制整组配色" : "复制失败");
}
</script>

<template>
  <div class="page tool-grid">
    <div v-for="s in colorSchemes" :key="s.name" class="panel panel-pad scheme">
      <div class="head">
        <div>
          <strong>{{ s.name }}</strong>
          <p class="hint">{{ s.usage }}</p>
        </div>
        <button type="button" class="link" @click="copyAll(s.colors)">复制全部</button>
      </div>
      <div class="swatches">
        <button
          v-for="c in s.colors"
          :key="c"
          type="button"
          class="swatch"
          :style="{ background: c }"
          :title="c"
          @click="copy(c)"
        />
      </div>
      <div class="codes mono">
        <span v-for="c in s.colors" :key="c" @click="copy(c)">{{ c }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.scheme { display: flex; flex-direction: column; gap: 10px; }
.head { display: flex; justify-content: space-between; align-items: start; gap: 8px; }
.head p { margin: 2px 0 0; }
.link { border: 0; background: transparent; color: #b45309; cursor: pointer; font-size: 12px; }
.swatches { display: flex; height: 52px; border-radius: 10px; overflow: hidden; border: 1px solid var(--line); }
.swatch { flex: 1; border: 0; cursor: pointer; }
.codes { display: flex; flex-wrap: wrap; gap: 8px; font-size: 11px; color: var(--muted); }
.codes span { cursor: pointer; }
.codes span:hover { color: #b45309; }
</style>
