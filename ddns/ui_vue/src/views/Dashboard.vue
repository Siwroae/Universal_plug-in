<script setup lang="ts">
import { ref, onMounted, onUnmounted } from "vue";
import { NCard, NSpace, NText, NButton, NIcon, NSpin, useMessage } from "naive-ui";
import { GlobeOutline, CopyOutline, RefreshOutline, FlashOutline, ListOutline } from "@vicons/ionicons5";
import { useAppStore } from "@/stores/app";

const store = useAppStore();
const message = useMessage();
const refreshing = ref(false);

let pollTimer: ReturnType<typeof setInterval> | null = null;

onMounted(() => {
  pollTimer = setInterval(async () => {
    if (store.publicIp) {
      clearInterval(pollTimer!);
      pollTimer = null;
      return;
    }
    await store.refreshStatus();
    if (store.publicIp && pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }, 2000);
});

onUnmounted(() => {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
});

async function copyIp() {
  if (!store.publicIp) return;
  try {
    await navigator.clipboard.writeText(store.publicIp);
    message.success("已复制公网 IP");
  } catch {
    message.error("复制失败，请手动选择复制");
  }
}

async function refreshIp() {
  refreshing.value = true;
  try {
    const result = await store.doRefreshIp();
    if (result?.success === false) {
      message.error(result.error || "刷新失败");
    } else {
      message.success("公网 IP 已更新");
    }
  } catch (e: any) {
    message.error(e?.response?.data?.detail || "刷新失败");
  } finally {
    refreshing.value = false;
  }
}
</script>

<template>
  <NCard class="panel-card ip-card" size="small" :bordered="false">
    <div class="ip-layout">
      <div class="ip-main">
        <div class="ip-label">
          <NIcon size="15" color="#0f766e"><GlobeOutline /></NIcon>
          <span>当前公网 IP</span>
        </div>
        <div class="ip-value-row">
          <template v-if="store.publicIp">
            <span class="ip-text">{{ store.publicIp }}</span>
          </template>
          <template v-else-if="store.status.ip_error">
            <span class="ip-error">{{ store.status.ip_error }}</span>
          </template>
          <template v-else>
            <NSpin :size="18" />
            <span class="ip-pending">正在检测公网地址…</span>
          </template>
        </div>
      </div>

      <div class="ip-stats">
        <div class="stat-chip">
          <NIcon size="16"><FlashOutline /></NIcon>
          <div>
            <div class="stat-label">服务</div>
            <div class="stat-value">{{ store.serviceRunning ? "运行中" : "已停止" }}</div>
          </div>
        </div>
        <div class="stat-chip">
          <NIcon size="16"><ListOutline /></NIcon>
          <div>
            <div class="stat-label">任务</div>
            <div class="stat-value">{{ store.status.task_count }}</div>
          </div>
        </div>
      </div>

      <NSpace class="ip-actions" :size="8">
        <NButton size="small" secondary @click="copyIp" :disabled="!store.publicIp">
          <template #icon><NIcon><CopyOutline /></NIcon></template>
          复制
        </NButton>
        <NButton size="small" type="primary" :loading="refreshing" @click="refreshIp">
          <template #icon><NIcon><RefreshOutline /></NIcon></template>
          刷新
        </NButton>
      </NSpace>
    </div>
  </NCard>
</template>

<style scoped>
.ip-card { overflow: hidden; }
.ip-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.4fr) auto auto;
  gap: 18px;
  align-items: center;
}
.ip-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--ddns-muted);
  margin-bottom: 8px;
}
.ip-value-row {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 34px;
}
.ip-text {
  font-family: var(--ddns-mono);
  font-size: 26px;
  font-weight: 600;
  letter-spacing: -0.03em;
  color: #0f766e;
  background: linear-gradient(120deg, #0f766e, #0284c7);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.ip-error { color: var(--ddns-danger); font-size: 13px; }
.ip-pending { color: var(--ddns-muted); font-size: 14px; }
.ip-stats {
  display: flex;
  gap: 10px;
}
.stat-chip {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 112px;
  padding: 10px 12px;
  border-radius: 12px;
  background: rgba(15, 118, 110, 0.06);
  color: #0f766e;
}
.stat-label {
  font-size: 11px;
  color: var(--ddns-muted);
}
.stat-value {
  font-size: 14px;
  font-weight: 650;
  color: var(--ddns-text);
}
@media (max-width: 860px) {
  .ip-layout {
    grid-template-columns: 1fr;
    align-items: start;
  }
  .ip-stats { width: 100%; }
  .stat-chip { flex: 1; }
  .ip-text { font-size: 22px; }
}
</style>
