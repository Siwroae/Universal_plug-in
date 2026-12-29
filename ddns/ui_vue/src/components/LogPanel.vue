<script setup lang="ts">
import { ref, onMounted, onUnmounted, nextTick } from "vue";
import { NCard, NButton, NScrollbar, NText, NSpace, NIcon, useMessage } from "naive-ui";
import { CopyOutline, TrashOutline } from "@vicons/ionicons5";
import { useAppStore } from "@/stores/app";
import { getToken } from "@/api/client";

const store = useAppStore();
const message = useMessage();
const logContainer = ref<InstanceType<typeof NScrollbar> | null>(null);
const sseConnected = ref(false);
let eventSource: EventSource | null = null;
let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
let disposed = false;

function scrollToBottom() {
  nextTick(() => {
    const el = logContainer.value?.$el?.querySelector?.(".n-scrollbar-content");
    if (el) el.scrollTop = el.scrollHeight;
  });
}

function connectLogs() {
  if (disposed) return;
  eventSource?.close();
  const token = getToken();
  const url = token ? `/api/logs?token=${encodeURIComponent(token)}` : "/api/logs";
  eventSource = new EventSource(url);
  eventSource.onmessage = (e) => {
    store.addLog(e.data);
    scrollToBottom();
  };
  eventSource.onerror = () => {
    sseConnected.value = false;
    eventSource?.close();
    eventSource = null;
    if (!disposed && !reconnectTimer) {
      reconnectTimer = setTimeout(() => {
        reconnectTimer = null;
        connectLogs();
      }, 3000);
    }
  };
  eventSource.onopen = () => {
    sseConnected.value = true;
  };
}

async function copyLogs() {
  if (!store.logs.length) {
    message.warning("暂无日志可复制");
    return;
  }
  try {
    await navigator.clipboard.writeText(store.logs.join("\n"));
    message.success(`已复制 ${store.logs.length} 条日志`);
  } catch {
    message.error("复制失败，请手动选择复制");
  }
}

function clearLogs() {
  if (!store.logs.length) return;
  store.clearLogs();
  message.success("日志已清空");
}

onMounted(() => {
  connectLogs();
});

onUnmounted(() => {
  disposed = true;
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
  eventSource?.close();
  eventSource = null;
});
</script>

<template>
  <NCard class="panel-card log-card" size="small" :bordered="false">
    <template #header>
      <NSpace align="center" justify="space-between" style="width:100%">
        <NSpace align="center" :size="10">
          <NText strong class="section-title">运行日志</NText>
          <span class="conn-pill" :class="{ on: sseConnected }">
            <span class="conn-dot" />
            {{ sseConnected ? "实时连接" : "重连中…" }}
          </span>
        </NSpace>
        <NSpace :size="6">
          <NButton
            size="tiny"
            secondary
            :disabled="!store.logs.length"
            @click="copyLogs"
          >
            <template #icon><NIcon><CopyOutline /></NIcon></template>
            复制
          </NButton>
          <NButton
            size="tiny"
            secondary
            type="warning"
            :disabled="!store.logs.length"
            @click="clearLogs"
          >
            <template #icon><NIcon><TrashOutline /></NIcon></template>
            清空
          </NButton>
        </NSpace>
      </NSpace>
    </template>
    <div class="log-shell">
      <NScrollbar ref="logContainer" style="max-height:260px" trigger="none">
        <div class="log-content">
          <div v-if="!store.logs.length" class="log-empty">
            <NText depth="3">暂无日志，任务执行后会显示在这里</NText>
          </div>
          <div
            v-for="(line, i) in store.logs"
            :key="i"
            class="log-line"
            :class="{
              err: /失败|错误|无效|Error/i.test(line),
              ok: /已更新|已创建|成功|未变化/i.test(line),
            }"
          >{{ line }}</div>
        </div>
      </NScrollbar>
    </div>
  </NCard>
</template>

<style scoped>
.section-title { font-size: 16px; }
.conn-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 11px;
  color: var(--ddns-muted);
  background: rgba(100, 116, 139, 0.1);
}
.conn-pill.on {
  color: #047857;
  background: rgba(16, 185, 129, 0.12);
}
.conn-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #94a3b8;
}
.conn-pill.on .conn-dot {
  background: #10b981;
  box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.16);
}
.log-shell {
  border-radius: 12px;
  background: linear-gradient(180deg, #f7fafc, #f3f7fa);
  border: 1px solid rgba(15, 45, 70, 0.06);
  overflow: hidden;
}
.log-content {
  padding: 14px 16px;
  font-family: var(--ddns-mono);
  font-size: 12px;
}
.log-line {
  color: #334155;
  line-height: 1.75;
  white-space: pre-wrap;
  word-break: break-all;
}
.log-line.err { color: #b91c1c; }
.log-line.ok { color: #0f766e; }
.log-empty { text-align: center; padding: 28px 0; }
</style>
