<script setup lang="ts">
import { NButton, NSpace, useMessage } from "naive-ui";
import { copyWithToast, downloadText, downloadWithToast } from "@/utils/clipboard";

const props = defineProps<{
  leftLabel?: string;
  rightLabel?: string;
  left: string;
  right: string;
  status?: string;
  statusType?: "ok" | "err" | "";
  /** 右侧只读 */
  rightReadonly?: boolean;
  /** 显示交换按钮 */
  swapable?: boolean;
  /** 下载右侧结果的文件名；有值则显示下载按钮 */
  downloadName?: string;
  /** 示例左侧内容；有值则显示「示例」按钮 */
  sampleLeft?: string;
  sampleRight?: string;
}>();

const emit = defineEmits<{
  "update:left": [string];
  "update:right": [string];
  swap: [];
  sample: [];
}>();

const message = useMessage();

async function copy(side: "left" | "right") {
  const text = side === "left" ? props.left : props.right;
  await copyWithToast(text, message);
}

function clear(side: "left" | "right") {
  if (side === "left") emit("update:left", "");
  else emit("update:right", "");
}

function swap() {
  const l = props.left;
  const r = props.right;
  emit("update:left", r);
  emit("update:right", l);
  emit("swap");
}

function fillSample() {
  if (props.sampleLeft !== undefined) emit("update:left", props.sampleLeft);
  if (props.sampleRight !== undefined) emit("update:right", props.sampleRight);
  emit("sample");
}

async function downloadRight() {
  if (!props.downloadName) return;
  await downloadWithToast(message, () => downloadText(props.downloadName!, props.right || ""));
}
</script>

<template>
  <div class="dual">
    <div class="toolbar">
      <slot name="actions" />
      <NSpace :size="8">
        <NButton v-if="swapable !== false" quaternary @click="swap">交换两侧</NButton>
        <NButton v-if="sampleLeft !== undefined" quaternary @click="fillSample">填入示例</NButton>
        <NButton v-if="downloadName" quaternary :disabled="!right" @click="downloadRight">下载结果</NButton>
      </NSpace>
      <NSpace v-if="status">
        <span :class="statusType">{{ status }}</span>
      </NSpace>
    </div>
    <div class="editor-grid">
      <div class="editor-col">
        <div class="col-head">
          <span>{{ leftLabel || "输入" }}</span>
          <NSpace :size="8">
            <NButton text size="tiny" @click="copy('left')">复制</NButton>
            <NButton text size="tiny" @click="clear('left')">清空</NButton>
          </NSpace>
        </div>
        <textarea
          class="box"
          :value="left"
          spellcheck="false"
          @input="emit('update:left', ($event.target as HTMLTextAreaElement).value)"
        />
      </div>
      <div class="editor-col">
        <div class="col-head">
          <span>{{ rightLabel || "输出" }}</span>
          <NSpace :size="8">
            <NButton text size="tiny" @click="copy('right')">复制</NButton>
            <NButton text size="tiny" @click="clear('right')">清空</NButton>
          </NSpace>
        </div>
        <textarea
          class="box"
          :value="right"
          spellcheck="false"
          :readonly="rightReadonly"
          @input="emit('update:right', ($event.target as HTMLTextAreaElement).value)"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.dual { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.col-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  font-size: 13px;
  color: var(--muted);
}
</style>
