<script setup lang="ts">
import { filesFromDataTransfer } from "@/utils/imageFiles";

const props = defineProps<{
  accept?: string;
  multiple?: boolean;
  hint?: string;
  compact?: boolean;
}>();

const emit = defineEmits<{
  files: [File[]];
}>();

function take(list: FileList | File[] | null) {
  if (!list) return;
  const arr = Array.from(list);
  if (!arr.length) return;
  emit("files", props.multiple ? arr : [arr[0]!]);
}

function onChange(e: Event) {
  take((e.target as HTMLInputElement).files);
  (e.target as HTMLInputElement).value = "";
}

async function onDrop(e: DragEvent) {
  e.preventDefault();
  if (props.multiple) take(await filesFromDataTransfer(e.dataTransfer));
  else take(e.dataTransfer?.files || null);
}
</script>

<template>
  <label class="dropzone" :class="{ compact }" @dragover.prevent @drop="onDrop">
    <input type="file" :accept="accept || '*/*'" :multiple="multiple" hidden @change="onChange" />
    <slot>{{ hint || "点击或拖拽文件到此处" }}</slot>
  </label>
</template>

<style scoped>
.dropzone {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 72px;
  padding: 12px 16px;
  border: 1px dashed var(--line);
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.65);
  color: var(--muted);
  font-size: 13px;
  cursor: pointer;
  text-align: center;
}
.dropzone.compact {
  height: 34px;
  min-height: 34px;
  padding: 0 14px;
  white-space: nowrap;
}
.dropzone:hover { border-color: #e8a317; color: #b45309; }
</style>
