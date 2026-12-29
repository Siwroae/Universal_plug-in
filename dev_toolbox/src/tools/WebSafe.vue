<script setup lang="ts">
import { useMessage } from "naive-ui";
import { webSafeColors } from "@/data/frontend";
import { copyText } from "@/utils/clipboard";

const colors = webSafeColors();
const message = useMessage();
async function copy(hex: string) {
  const ok = await copyText(hex);
  message[ok ? "success" : "error"](ok ? `已复制 ${hex}` : "复制失败");
}
</script>

<template>
  <div class="page">
    <p class="hint">共 {{ colors.length }} 色（R/G/B 各 0、51、102、153、204、255）。点击复制 HEX。</p>
    <div class="safe-grid">
      <button
        v-for="c in colors"
        :key="c"
        type="button"
        class="cell"
        :style="{ background: c }"
        :title="c"
        @click="copy(c)"
      />
    </div>
  </div>
</template>

<style scoped>
.safe-grid {
  display: grid;
  grid-template-columns: repeat(36, minmax(0, 1fr));
  gap: 2px;
  border: 1px solid var(--line);
  border-radius: 12px;
  overflow: hidden;
  background: #fff;
  padding: 4px;
}
.cell { aspect-ratio: 1; border: 0; cursor: pointer; border-radius: 2px; }
@media (max-width: 900px) {
  .safe-grid { grid-template-columns: repeat(18, minmax(0, 1fr)); }
}
</style>
