<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from "vue";
import { NButton, NSelect } from "naive-ui";

const mode = ref<"25" | "15" | "5">("25");
const remaining = ref(25 * 60);
const running = ref(false);
let timer = 0;

const modes = [
  { label: "专注 25 分", value: "25" },
  { label: "短专注 15 分", value: "15" },
  { label: "休息 5 分", value: "5" },
];

const display = computed(() => {
  const m = Math.floor(remaining.value / 60);
  const s = remaining.value % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
});

function reset() {
  running.value = false;
  window.clearInterval(timer);
  remaining.value = Number(mode.value) * 60;
}

function notify(title: string) {
  try {
    if (Notification.permission === "granted") new Notification(title);
    else if (Notification.permission !== "denied") {
      void Notification.requestPermission().then((p) => {
        if (p === "granted") new Notification(title);
      });
    }
  } catch {
    /* ignore */
  }
}

function toggle() {
  if (running.value) {
    running.value = false;
    window.clearInterval(timer);
    return;
  }
  running.value = true;
  timer = window.setInterval(() => {
    if (remaining.value <= 1) {
      remaining.value = 0;
      running.value = false;
      window.clearInterval(timer);
      notify(mode.value === "5" ? "休息结束，继续加油" : "番茄钟结束，休息一下吧");
      return;
    }
    remaining.value -= 1;
  }, 1000);
}

onBeforeUnmount(() => window.clearInterval(timer));
</script>

<template>
  <div class="pomo-page">
    <div class="toolbar">
      <NSelect v-model:value="mode" :options="modes" style="width: 160px" :disabled="running" @update:value="reset" />
      <NButton type="primary" @click="toggle">{{ running ? "暂停" : "开始" }}</NButton>
      <NButton @click="reset">重置</NButton>
    </div>
    <div class="panel panel-pad clock">
      <strong class="mono">{{ display }}</strong>
    </div>
    <p class="hint">可请求系统通知；计时仅在本机运行。</p>
  </div>
</template>

<style scoped>
.pomo-page { display: flex; flex-direction: column; gap: 12px; max-width: 420px; }
.clock { text-align: center; padding: 36px; }
.clock strong { font-size: 56px; letter-spacing: 0.06em; }
</style>
