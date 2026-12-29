<script setup lang="ts">
import {
  NConfigProvider,
  NMessageProvider,
  NNotificationProvider,
  NDialogProvider,
  type GlobalThemeOverrides,
} from "naive-ui";
import MainView from "@/views/MainView.vue";

const themeOverrides: GlobalThemeOverrides = {
  common: {
    primaryColor: "#7c3aed",
    primaryColorHover: "#6d28d9",
    primaryColorPressed: "#5b21b6",
    primaryColorSuppl: "#8b5cf6",
    borderRadius: "10px",
    fontFamily: '"Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif',
  },
  Button: {
    heightMedium: "34px",
    heightSmall: "28px",
    fontWeight: "600",
  },
  Input: {
    heightMedium: "34px",
  },
};
</script>

<template>
  <div class="root">
    <NConfigProvider :theme-overrides="themeOverrides">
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
.root .n-config-provider,
.root .n-message-provider,
.root .n-notification-provider,
.root .n-dialog-provider {
  height: 100%;
  min-height: 0;
}
</style>
