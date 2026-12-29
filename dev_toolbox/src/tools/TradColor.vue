<script setup lang="ts">
import { ref } from "vue";
import { NTabs, NTabPane, useMessage } from "naive-ui";
import { cnColors, jpColors } from "@/data/frontend";
import { copyText } from "@/utils/clipboard";

const tab = ref("cn");
const message = useMessage();
async function copy(hex: string) {
  const ok = await copyText(hex);
  message[ok ? "success" : "error"](ok ? `已复制 ${hex}` : "复制失败");
}
</script>

<template>
  <div class="page">
    <NTabs v-model:value="tab" type="segment">
      <NTabPane name="cn" tab="中国传统色">
        <div class="grid">
          <button
            v-for="c in cnColors"
            :key="c.name"
            type="button"
            class="chip"
            @click="copy(c.hex)"
          >
            <span class="dot" :style="{ background: c.hex }" />
            <div>
              <strong>{{ c.name }}</strong>
              <div class="mono">{{ c.hex }}</div>
            </div>
          </button>
        </div>
      </NTabPane>
      <NTabPane name="jp" tab="日本传统色">
        <div class="grid">
          <button
            v-for="c in jpColors"
            :key="c.name"
            type="button"
            class="chip"
            @click="copy(c.hex)"
          >
            <span class="dot" :style="{ background: c.hex }" />
            <div>
              <strong>{{ c.name }}</strong>
              <div class="mono">{{ c.hex }} {{ c.desc || "" }}</div>
            </div>
          </button>
        </div>
      </NTabPane>
    </NTabs>
  </div>
</template>

<style scoped>
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 10px; padding-top: 12px; }
.chip {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fff;
  cursor: pointer;
  text-align: left;
}
.dot { width: 36px; height: 36px; border-radius: 10px; flex-shrink: 0; border: 1px solid rgba(0,0,0,.06); }
.mono { font-size: 11px; color: var(--muted); margin-top: 2px; }
</style>
