<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from "vue";

const props = defineProps<{
  src: string;
  fallback?: string;
  label?: string;
}>();

const MAX = 6;
let active = 0;
const waiters: Array<() => void> = [];

function wake() {
  active = Math.max(0, active - 1);
  waiters.shift()?.();
}

const root = ref<HTMLElement | null>(null);
const imgRef = ref<HTMLImageElement | null>(null);
const shown = ref(false);
const loaded = ref(false);
const failed = ref(false);
let started = false;
let holding = false;
let queued: (() => void) | null = null;
let alive = true;
let token = 0;
let retryTimer = 0;
let detach = () => {};
let observer: IntersectionObserver | null = null;

function dropQueue() {
  if (!queued) return;
  const index = waiters.indexOf(queued);
  if (index >= 0) waiters.splice(index, 1);
  queued = null;
}

function finishSlot() {
  if (!holding) return;
  holding = false;
  wake();
}

type Stage = "primary" | "fallback" | "retry";

function paint(url: string, stage: Stage) {
  const img = imgRef.value;
  if (!alive || !img || !url) return;
  detach();
  const mine = ++token;
  window.clearTimeout(retryTimer);

  const fail = () => {
    const fb = (props.fallback || "").trim();
    if (stage === "primary" && fb && fb !== url) {
      paint(fb, "fallback");
      return;
    }
    if (stage !== "retry") {
      retryTimer = window.setTimeout(() => {
        if (alive && mine === token) paint(url, "retry");
      }, 700);
      return;
    }
    failed.value = true;
    finishSlot();
  };

  const onLoad = () => {
    img.removeEventListener("error", onErr);
    if (!alive || mine !== token) return;
    if (img.naturalWidth > 0) {
      loaded.value = true;
      failed.value = false;
      finishSlot();
      return;
    }
    fail();
  };
  const onErr = () => {
    img.removeEventListener("load", onLoad);
    if (!alive || mine !== token) return;
    fail();
  };

  detach = () => {
    img.removeEventListener("load", onLoad);
    img.removeEventListener("error", onErr);
  };
  img.removeAttribute("src");
  img.addEventListener("load", onLoad);
  img.addEventListener("error", onErr);
  img.src = url;
}

async function begin() {
  if (!alive || !shown.value || !props.src || started || holding) return;
  if (active >= MAX) {
    await new Promise<void>((resolve) => {
      queued = () => {
        queued = null;
        resolve();
      };
      waiters.push(queued);
    });
    if (!alive || !shown.value || started) {
      waiters.shift()?.();
      return;
    }
  }
  active += 1;
  holding = true;
  started = true;
  await nextTick();
  paint(props.src, "primary");
}

onMounted(() => {
  observer = new IntersectionObserver(
    (entries) => {
      if (!entries.some((entry) => entry.isIntersecting)) return;
      shown.value = true;
      observer?.disconnect();
      void begin();
    },
    { rootMargin: "480px 0px" },
  );
  if (root.value) observer.observe(root.value);
});

onUnmounted(() => {
  alive = false;
  token += 1;
  detach();
  observer?.disconnect();
  window.clearTimeout(retryTimer);
  dropQueue();
  finishSlot();
});
</script>

<template>
  <div ref="root" class="cover">
    <div v-if="!loaded && !failed" class="sk" />
    <img ref="imgRef" alt="" :class="{ ready: loaded }" />
    <div v-if="failed" class="miss">{{ label || "封面" }}</div>
  </div>
</template>

<style scoped>
.cover {
  position: absolute;
  inset: 0;
  background: #0f172a;
}
.cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  opacity: 0;
}
.cover img.ready {
  opacity: 1;
}
.sk {
  position: absolute;
  inset: 0;
  background: linear-gradient(100deg, #0f172a 30%, #1e293b 50%, #0f172a 70%);
  background-size: 200% 100%;
  animation: shine 1.1s ease-in-out infinite;
}
.miss {
  position: relative;
  z-index: 1;
  height: 100%;
  display: grid;
  place-items: center;
  color: #64748b;
  font-size: 13px;
}
@keyframes shine {
  to { background-position: -200% 0; }
}
</style>
