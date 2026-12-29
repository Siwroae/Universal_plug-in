<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { NButton, NInput, useMessage } from "naive-ui";
import { copyWithToast } from "@/utils/clipboard";

const now = ref(Date.now());
let timer = 0;
onMounted(() => { timer = window.setInterval(() => { now.value = Date.now(); }, 1000); });
onBeforeUnmount(() => window.clearInterval(timer));

const input = ref(String(Math.floor(Date.now() / 1000)));
const dateInput = ref("");
const message = useMessage();

function pad(n: number) { return String(n).padStart(2, "0"); }
function fmt(d: Date) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

const parsed = computed(() => {
  const raw = input.value.trim();
  if (!raw) return null;
  const num = Number(raw);
  if (!Number.isFinite(num)) return { error: "请输入数字时间戳" };
  const ms = raw.length <= 10 ? num * 1000 : num;
  const d = new Date(ms);
  if (Number.isNaN(d.getTime())) return { error: "无效时间戳" };
  return {
    local: fmt(d),
    utc: d.toISOString().replace("T", " ").replace("Z", " UTC"),
    iso: d.toISOString(),
    seconds: Math.floor(d.getTime() / 1000),
    millis: d.getTime(),
  };
});

function fromDate() {
  if (!dateInput.value.trim()) {
    message.warning("请输入日期时间");
    return;
  }
  const d = new Date(dateInput.value.replace(" ", "T"));
  if (Number.isNaN(d.getTime())) {
    message.error("无效日期，请使用如 2026-09-15 13:00:00");
    return;
  }
  input.value = String(Math.floor(d.getTime() / 1000));
}

function useNow() {
  input.value = String(Math.floor(Date.now() / 1000));
  dateInput.value = fmt(new Date());
}
</script>

<template>
  <div class="ts-page">
    <div class="panel panel-pad clock">
      <div>
        <div class="hint">当前时间</div>
        <strong>{{ fmt(new Date(now)) }}</strong>
      </div>
      <div>
        <div class="hint">秒</div>
        <strong class="mono click" title="点击复制" @click="copyWithToast(String(Math.floor(now / 1000)), message)">{{ Math.floor(now / 1000) }}</strong>
      </div>
      <div>
        <div class="hint">毫秒</div>
        <strong class="mono click" title="点击复制" @click="copyWithToast(String(now), message)">{{ now }}</strong>
      </div>
      <NButton @click="useNow">填入现在</NButton>
    </div>
    <div class="editor-grid">
      <div class="panel panel-pad" style="display:flex;flex-direction:column;gap:10px">
        <label>时间戳（10 位秒 / 13 位毫秒）</label>
        <NInput v-model:value="input" class="mono" />
        <label>日期时间</label>
        <NInput v-model:value="dateInput" placeholder="2026-09-15 13:00:00" @keyup.enter="fromDate" />
        <NButton @click="fromDate">日期 → 时间戳</NButton>
      </div>
      <div class="panel panel-pad">
        <p v-if="!parsed" class="hint">请输入时间戳</p>
        <p v-else-if="'error' in parsed" class="err">{{ parsed.error }}</p>
        <template v-else>
          <p class="click" @click="copyWithToast(parsed.local, message)"><b>本地：</b>{{ parsed.local }}</p>
          <p class="click" @click="copyWithToast(parsed.utc, message)"><b>UTC：</b>{{ parsed.utc }}</p>
          <p class="click" @click="copyWithToast(parsed.iso, message)"><b>ISO：</b>{{ parsed.iso }}</p>
          <p class="click" @click="copyWithToast(String(parsed.seconds), message)"><b>秒：</b><span class="mono">{{ parsed.seconds }}</span></p>
          <p class="click" @click="copyWithToast(String(parsed.millis), message)"><b>毫秒：</b><span class="mono">{{ parsed.millis }}</span></p>
          <p class="hint">点击任意行复制</p>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ts-page { display: flex; flex-direction: column; gap: 12px; }
.clock { display: flex; gap: 24px; align-items: center; flex-wrap: wrap; }
.clock strong { font-size: 22px; }
.click { cursor: pointer; }
.click:hover { color: #b45309; }
</style>
