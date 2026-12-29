<script lang="ts">
let active = 0;
const waiters: Array<() => void> = [];
const MAX = 10;
</script>

<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from "vue";

const props = defineProps<{
  src: string;
  fallback?: string;
  alt?: string;
  width?: number;
  height?: number;
}>();

const emit = defineEmits<{ click: [] }>();

const root = ref<HTMLElement | null>(null);
const shown = ref(false);
const loaded = ref(false);
const failed = ref(false);
const realSrc = ref("");
const attempts = ref(0);
const MAX_RETRY = 2;
let observer: IntersectionObserver | null = null;
let generation = 0;
let holding = false;
let retryTimer = 0;

function srcForAttempt() {
  if (!props.src || attempts.value <= 0) return props.src;
  const join = props.src.includes("?") ? "&" : "?";
  return `${props.src}${join}retry=${attempts.value}`;
}

function acquire(): Promise<void> {
  if (active < MAX) {
    active += 1;
    return Promise.resolve();
  }
  return new Promise((resolve) => {
    waiters.push(() => {
      active += 1;
      resolve();
    });
  });
}

function releaseSlot() {
  active = Math.max(0, active - 1);
  const next = waiters.shift();
  if (next) next();
}

function release() {
  if (!holding) return;
  holding = false;
  releaseSlot();
}

async function startLoad() {
  const target = srcForAttempt();
  if (!target || realSrc.value === target) return;
  const version = ++generation;
  await acquire();
  if (version !== generation || !shown.value) {
    releaseSlot();
    return;
  }
  holding = true;
  realSrc.value = target;
}

function onLoad() {
  loaded.value = true;
  release();
}

function onError() {
  if (props.fallback && realSrc.value !== props.fallback) {
    realSrc.value = props.fallback;
    return;
  }
  if (attempts.value < MAX_RETRY) {
    attempts.value += 1;
    release();
    realSrc.value = "";
    window.clearTimeout(retryTimer);
    retryTimer = window.setTimeout(() => {
      if (!shown.value || loaded.value) return;
      realSrc.value = "";
      void startLoad();
    }, 400 * attempts.value);
    return;
  }
  failed.value = true;
  release();
}

function retry() {
  window.clearTimeout(retryTimer);
  attempts.value = 0;
  failed.value = false;
  loaded.value = false;
  realSrc.value = "";
  void startLoad();
}

function observe() {
  observer?.disconnect();
  if (!root.value) return;
  observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((e) => e.isIntersecting)) {
        shown.value = true;
        void startLoad();
        observer?.disconnect();
      }
    },
    { rootMargin: "480px 0px" },
  );
  observer.observe(root.value);
}

onMounted(observe);
onUnmounted(() => {
  observer?.disconnect();
  window.clearTimeout(retryTimer);
  generation++;
  release();
});

watch(
  () => props.src,
  () => {
    window.clearTimeout(retryTimer);
    generation++;
    release();
    attempts.value = 0;
    loaded.value = false;
    failed.value = false;
    realSrc.value = "";
    shown.value = false;
    observe();
  },
);

const ratioStyle = () => {
  const w = props.width || 4;
  const h = props.height || 3;
  const ratio = Math.min(2.2, Math.max(0.55, w / h));
  return { aspectRatio: String(ratio) };
};
</script>

<template>
  <div ref="root" class="lazy-thumb" :style="ratioStyle()" @click="emit('click')">
    <button v-if="failed" class="retry" @click.stop="retry">缩略图加载失败，重试</button>
    <div v-else-if="!loaded" class="ph" />
    <img
      v-if="realSrc && !failed"
      :src="realSrc"
      :alt="alt || ''"
      decoding="async"
      @load="onLoad"
      @error="onError"
      :class="{ ready: loaded }"
    />
  </div>
</template>

<style scoped>
.lazy-thumb {
  position: relative;
  width: 100%;
  background: #1a1028;
  overflow: hidden;
  cursor: zoom-in;
}
.retry { width: 100%; height: 100%; color: #ddd6fe; background: transparent; border: 0; cursor: pointer; }
.ph {
  position: absolute;
  inset: 0;
  background: linear-gradient(110deg, #1a1028 20%, #2a1844 45%, #1a1028 70%);
  background-size: 200% 100%;
  animation: shimmer 1.2s linear infinite;
}
@keyframes shimmer {
  from { background-position: 100% 0; }
  to { background-position: -100% 0; }
}
img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: contain;
  object-position: center;
  opacity: 0;
  transition: opacity 0.2s ease;
  display: block;
}
img.ready {
  opacity: 1;
}
</style>
