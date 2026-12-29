<script setup lang="ts">
import {
  NConfigProvider,
  NMessageProvider,
  NNotificationProvider,
  NDialogProvider,
  darkTheme,
  type GlobalThemeOverrides,
} from "naive-ui";
import MainView from "@/views/MainView.vue";

const themeOverrides: GlobalThemeOverrides = {
  common: {
    primaryColor: "#22d3ee",
    primaryColorHover: "#67e8f9",
    primaryColorPressed: "#06b6d4",
    primaryColorSuppl: "#22d3ee",
    borderRadius: "12px",
    fontFamily: '"Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif',
    bodyColor: "#0b0d12",
    cardColor: "#141824",
  },
  Button: {
    heightMedium: "34px",
    heightSmall: "28px",
    fontWeight: "600",
  },
  Input: {
    heightMedium: "36px",
  },
};
</script>

<template>
  <div class="root">
    <NConfigProvider :theme="darkTheme" :theme-overrides="themeOverrides">
      <NMessageProvider>
        <NNotificationProvider>
          <NDialogProvider>
            <MainView />
          </NDialogProvider>
        </NNotificationProvider>
      </NMessageProvider>
    </NConfigProvider>
  </div>
</template>

<style>
/* 全局样式（非 scoped），不要在这里用 :deep()，否则浏览器会把整条规则丢弃 */
html, body, #app {
  height: 100%;
  margin: 0;
  overflow: hidden;
}
.root {
  height: 100%;
  min-height: 0;
  overflow: hidden;
}
/* naive-ui 的 NConfigProvider 会渲染一层真实 div，必须把高度传下去 */
.root .n-config-provider,
.root .n-message-provider,
.root .n-notification-provider,
.root .n-dialog-provider {
  height: 100%;
  min-height: 0;
}
</style>
