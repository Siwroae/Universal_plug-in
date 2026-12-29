<script setup lang="ts">
import { NButton, NSpace, useMessage } from "naive-ui";
import { copyWithToast } from "@/utils/clipboard";

const props = defineProps<{
  value?: string;
  label?: string;
  showSample?: boolean;
  sampleLabel?: string;
}>();

const emit = defineEmits<{
  clear: [];
  sample: [];
}>();

const message = useMessage();

async function copy() {
  await copyWithToast(props.value || "", message);
}
</script>

<template>
  <div class="pane-actions">
    <span v-if="label" class="label">{{ label }}</span>
    <NSpace :size="8">
      <slot />
      <NButton text size="tiny" @click="copy">复制</NButton>
      <NButton text size="tiny" @click="emit('clear')">清空</NButton>
      <NButton v-if="showSample" text size="tiny" @click="emit('sample')">{{ sampleLabel || "示例" }}</NButton>
    </NSpace>
  </div>
</template>

<style scoped>
.pane-actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  font-size: 13px;
  color: var(--muted);
  gap: 8px;
}
.label { flex-shrink: 0; }
</style>
