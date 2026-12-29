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
    primaryColor: "#0d9488",
    primaryColorHover: "#0f766e",
    primaryColorPressed: "#115e59",
    borderRadius: "8px",
    fontFamily: '"Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif',
  },
};
</script>

<template>
  <NConfigProvider :theme-overrides="themeOverrides">
    <NMessageProvider>
      <NNotificationProvider>
        <NDialogProvider>
          <MainView />
        </NDialogProvider>
      </NNotificationProvider>
    </NMessageProvider>
  </NConfigProvider>
</template>
