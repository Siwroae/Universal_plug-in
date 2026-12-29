<script setup lang="ts">
import { ref, onMounted, watch } from "vue";
import {
  NConfigProvider, NLayout, NLayoutHeader, NLayoutContent,
  NMessageProvider, NNotificationProvider, NDialogProvider,
  NSpace, NButton, NTag, NText, NIcon, NSpin, NTabs, NTabPane,
} from "naive-ui";
import { PulseOutline, RefreshOutline, LogOutOutline } from "@vicons/ionicons5";
import { useAppStore } from "@/stores/app";
import Dashboard from "@/views/Dashboard.vue";
import TasksView from "@/views/Tasks.vue";
import LogPanel from "@/components/LogPanel.vue";
import Login from "@/views/Login.vue";

const store = useAppStore();
const activeSection = ref<"overview" | "tasks" | "logs">("overview");

onMounted(async () => {
  await store.checkAuth();
  if (store.isLoggedIn) {
    await store.loadAll();
  }
});

watch(
  () => store.isLoggedIn,
  async (loggedIn, prev) => {
    if (loggedIn && !prev) {
      await store.loadAll();
    }
  },
);
</script>

<template>
  <NConfigProvider :theme-overrides="themeOverrides">
    <NMessageProvider>
      <NNotificationProvider>
        <NDialogProvider>
          <div v-if="store.checkingAuth" class="loading-screen">
            <div class="loading-panel">
              <NSpin size="large" />
              <NText depth="3">正在启动…</NText>
            </div>
          </div>

          <Login v-else-if="!store.isLoggedIn" />

          <NLayout v-else class="app-layout">
            <NLayoutHeader class="app-header" bordered>
              <div class="header-inner">
                <div class="header-left">
                  <div class="brand-mark" aria-hidden="true">
                    <NIcon size="18"><PulseOutline /></NIcon>
                  </div>
                  <div class="brand-copy">
                    <NText class="app-title">Dynamic DDNS</NText>
                    <NText class="app-subtitle">动态域名更新</NText>
                  </div>
                  <NTag
                    :type="store.serviceRunning ? 'success' : 'default'"
                    size="small"
                    round
                    :bordered="false"
                    class="status-pill"
                  >
                    <span class="status-dot" :class="{ on: store.serviceRunning }" />
                    {{ store.serviceRunning ? "服务运行中" : "服务已停止" }}
                  </NTag>
                </div>
                <NSpace align="center" :size="8">
                  <NButton quaternary class="header-btn" @click="() => store.doRefreshIp()">
                    <template #icon><NIcon><RefreshOutline /></NIcon></template>
                    刷新 IP
                  </NButton>
                  <NButton
                    v-if="store.authEnabled"
                    quaternary
                    type="error"
                    class="header-btn"
                    @click="() => store.doLogout()"
                  >
                    <template #icon><NIcon><LogOutOutline /></NIcon></template>
                    退出
                  </NButton>
                </NSpace>
              </div>
            </NLayoutHeader>

            <NLayoutContent class="app-content">
              <div class="page-stack">
                <NTabs
                  v-model:value="activeSection"
                  type="line"
                  size="large"
                  animated
                  class="section-tabs"
                >
                  <NTabPane name="overview" tab="概览">
                    <section id="section-overview" class="section-pane">
                      <Dashboard />
                    </section>
                  </NTabPane>
                  <NTabPane name="tasks" tab="任务">
                    <section id="section-tasks" class="section-pane">
                      <TasksView />
                    </section>
                  </NTabPane>
                  <NTabPane name="logs" tab="日志">
                    <section id="section-logs" class="section-pane">
                      <LogPanel />
                    </section>
                  </NTabPane>
                </NTabs>
              </div>
            </NLayoutContent>
          </NLayout>
        </NDialogProvider>
      </NNotificationProvider>
    </NMessageProvider>
  </NConfigProvider>
</template>

<style>
.app-layout {
  min-height: 100vh;
  background: transparent !important;
}
.loading-screen {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
}
.loading-panel {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  padding: 28px 36px;
  border-radius: 18px;
  background: var(--ddns-surface);
  border: 1px solid var(--ddns-border);
  box-shadow: var(--ddns-shadow);
  backdrop-filter: blur(16px);
}
.app-header {
  position: sticky !important;
  top: 0;
  z-index: 20;
  background: rgba(255, 255, 255, 0.72) !important;
  backdrop-filter: blur(18px) saturate(1.2);
  -webkit-backdrop-filter: blur(18px) saturate(1.2);
  border-bottom: 1px solid var(--ddns-border) !important;
  padding: 14px 24px !important;
}
.header-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  max-width: 1120px;
  margin: 0 auto;
}
.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.brand-mark {
  width: 36px;
  height: 36px;
  border-radius: 12px;
  display: grid;
  place-items: center;
  color: #fff;
  background: linear-gradient(145deg, #14b8a6, #0f766e);
  box-shadow: 0 8px 18px rgba(15, 118, 110, 0.28);
  animation: brand-in 0.5s ease both;
}
.brand-copy {
  display: flex;
  flex-direction: column;
  line-height: 1.15;
}
.app-title {
  font-size: 17px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--ddns-text);
}
.app-subtitle {
  font-size: 11px;
  color: var(--ddns-muted);
}
.status-pill {
  margin-left: 4px;
}
.status-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 6px;
  border-radius: 50%;
  background: #94a3b8;
  vertical-align: middle;
}
.status-dot.on {
  background: #10b981;
  box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.18);
  animation: pulse-dot 1.8s ease-in-out infinite;
}
.header-btn {
  font-weight: 500;
}
.app-content {
  padding: 22px 24px 48px;
}
.page-stack {
  max-width: 1120px;
  margin: 0 auto;
  animation: rise-in 0.45s ease both;
}
.section-tabs :deep(.n-tabs-nav) {
  padding: 0 2px;
  margin-bottom: 14px;
}
.section-tabs :deep(.n-tabs-tab) {
  font-weight: 600;
  padding: 10px 4px 12px;
}
.section-tabs :deep(.n-tab-pane) {
  padding-top: 2px;
}
.section-pane {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.panel-card {
  background: var(--ddns-surface) !important;
  border: 1px solid var(--ddns-border) !important;
  border-radius: var(--ddns-radius) !important;
  box-shadow: var(--ddns-shadow);
  backdrop-filter: blur(14px);
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}
.panel-card:hover {
  box-shadow: 0 14px 36px rgba(19, 45, 70, 0.08);
}
@keyframes brand-in {
  from { opacity: 0; transform: scale(0.86) rotate(-6deg); }
  to { opacity: 1; transform: none; }
}
@keyframes rise-in {
  from { opacity: 0; transform: translateY(10px); }
  to { opacity: 1; transform: none; }
}
@keyframes pulse-dot {
  0%, 100% { box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.16); }
  50% { box-shadow: 0 0 0 5px rgba(16, 185, 129, 0.08); }
}
@media (max-width: 720px) {
  .app-header { padding: 12px 14px !important; }
  .app-content { padding: 14px 14px 36px; }
  .app-subtitle { display: none; }
}
</style>

<script lang="ts">
const themeOverrides = {
  common: {
    fontFamily: "Outfit, Microsoft YaHei, sans-serif",
    primaryColor: "#0f766e",
    primaryColorHover: "#0d9488",
    primaryColorPressed: "#115e59",
    primaryColorSuppl: "#14b8a6",
    successColor: "#059669",
    infoColor: "#0284c7",
    warningColor: "#d97706",
    errorColor: "#dc2626",
    borderRadius: "12px",
    fontSize: "14px",
  },
  Button: {
    borderRadiusSmall: "8px",
    borderRadiusMedium: "10px",
    borderRadiusLarge: "12px",
    fontWeight: "600",
  },
  Card: {
    borderRadius: "16px",
    paddingSmall: "16px 18px",
    titleFontWeight: "650",
  },
  Tag: { borderRadius: "999px" },
  Input: { borderRadius: "10px" },
  Select: { peers: { InternalSelection: { borderRadius: "10px" } } },
};
</script>
