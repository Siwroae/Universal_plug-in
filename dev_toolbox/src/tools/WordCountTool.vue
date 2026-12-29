<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, useMessage } from "naive-ui";
import { countText } from "@/utils/office";
import { copyWithToast } from "@/utils/clipboard";

const text = ref("");
const message = useMessage();
const stats = computed(() => countText(text.value));
</script>

<template>
  <div class="wc-page">
    <textarea v-model="text" class="box" placeholder="粘贴文本，即时统计…" spellcheck="false" />
    <div class="panel panel-pad grid">
      <div><span class="hint">字符（含空白）</span><strong>{{ stats.chars }}</strong></div>
      <div><span class="hint">字符（去空白）</span><strong>{{ stats.charsNoSpace }}</strong></div>
      <div><span class="hint">中文字</span><strong>{{ stats.cn }}</strong></div>
      <div><span class="hint">英文词</span><strong>{{ stats.enWords }}</strong></div>
      <div><span class="hint">行数</span><strong>{{ stats.lines }}</strong></div>
      <div><span class="hint">字节 UTF-8</span><strong>{{ stats.bytes }}</strong></div>
      <div><span class="hint">约阅读</span><strong>{{ stats.readMin }} 分钟</strong></div>
    </div>
    <NButton @click="copyWithToast(JSON.stringify(stats, null, 2), message)">复制统计 JSON</NButton>
  </div>
</template>

<style scoped>
.wc-page { display: flex; flex-direction: column; gap: 12px; }
.wc-page textarea.box { min-height: 280px; }
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 12px;
}
.grid strong { display: block; font-size: 22px; margin-top: 4px; }
</style>
