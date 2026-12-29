<script setup lang="ts">
import { NConfigProvider, NDialogProvider, NMessageProvider, NNotificationProvider, zhCN, dateZhCN } from "naive-ui";
import AppLayout from "@/components/AppLayout.vue";

const themeOverrides = {
  common: {
    primaryColor: "#c9840d",
    primaryColorHover: "#e8a317",
    primaryColorPressed: "#a36b0a",
    borderRadius: "10px",
    fontFamily: "Outfit, Microsoft YaHei, sans-serif",
  },
};
</script>

<template>
  <NConfigProvider :theme-overrides="themeOverrides" :locale="zhCN" :date-locale="dateZhCN">
    <NMessageProvider>
      <NNotificationProvider>
        <NDialogProvider>
          <AppLayout>
            <router-view />
          </AppLayout>
        </NDialogProvider>
      </NNotificationProvider>
    </NMessageProvider>
  </NConfigProvider>
</template>
