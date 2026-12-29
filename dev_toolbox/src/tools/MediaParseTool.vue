<script setup lang="ts">
import { ref } from "vue";
import { NButton, NInput, useMessage } from "naive-ui";

interface ParseOk {
  ok: true;
  title: string;
  author: string;
  site: string;
  pageUrl: string;
  thumbnail: string;
  thumbnailData?: string;
  kind: "video" | "images" | "audio";
  hasVideo: boolean;
  hasAudio: boolean;
  imageCount: number;
  duration: number | null;
}

const text = ref("");
const busy = ref(false);
const saving = ref("");
const result = ref<ParseOk | null>(null);
const error = ref("");
const folder = ref("");
const message = useMessage();

function api() {
  return window.pywebview?.api ?? null;
}

function clock(seconds: number | null): string {
  if (seconds == null || !Number.isFinite(seconds)) return "";
  const total = Math.round(seconds);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

async function parse() {
  const desktop = api();
  if (!desktop?.parse_share) {
    error.value = "解析需要在桌面版码工箱里使用。";
    result.value = null;
    return;
  }
  busy.value = true;
  error.value = "";
  result.value = null;
  folder.value = "";
  try {
    const res = await desktop.parse_share(text.value);
    if (!res.ok) {
      error.value = res.error || "解析失败";
      return;
    }
    result.value = res as unknown as ParseOk;
  } catch (err) {
    error.value = err instanceof Error ? err.message : "解析失败";
  } finally {
    busy.value = false;
  }
}

async function download(kind: string) {
  const desktop = api();
  if (!desktop?.download_share || !result.value) return;
  saving.value = kind;
  try {
    const res = await desktop.download_share(text.value, kind);
    if (!res.ok) {
      message.error(res.error || "下载失败");
      return;
    }
    folder.value = res.folder || "";
    message.success(`已保存 ${res.saved?.length || 1} 个文件`);
  } catch (err) {
    message.error(err instanceof Error ? err.message : "下载失败");
  } finally {
    saving.value = "";
  }
}

async function openFolder() {
  const desktop = api();
  if (!desktop?.open_folder) return;
  await desktop.open_folder(folder.value);
}
</script>

<template>
  <div class="page">
    <div class="toolbar">
      <NInput
        v-model:value="text"
        type="textarea"
        :autosize="{ minRows: 3, maxRows: 6 }"
        placeholder="直接粘贴分享文案，不用先去掉文字"
        @keyup.ctrl.enter="parse"
      />
    </div>
    <div class="toolbar">
      <NButton type="primary" :loading="busy" @click="parse">解析</NButton>
      <NButton v-if="folder" @click="openFolder">打开保存目录</NButton>
    </div>
    <p class="hint">支持 B站、TikTok、小红书、微博、Instagram、YouTube 等公开链接。抖音经常拦截未登录的解析。文件默认保存到「下载 / 码工箱解析」；下载文件夹被系统拦截时，会保存到程序旁边的 downloads 目录。</p>
    <p v-if="error" class="panel panel-pad miss">{{ error }}</p>
    <div v-else-if="result" class="panel panel-pad card">
      <img
        v-if="result.thumbnailData || result.thumbnail"
        class="thumb"
        :src="result.thumbnailData || result.thumbnail"
        referrerpolicy="no-referrer"
        alt=""
      />
      <div class="meta">
        <p class="title">{{ result.title }}</p>
        <p class="sub">
          <span v-if="result.author">{{ result.author }}</span>
          <span v-if="result.site">{{ result.site }}</span>
          <span v-if="clock(result.duration)">{{ clock(result.duration) }}</span>
          <span v-if="result.imageCount">{{ result.imageCount }} 张图片</span>
        </p>
        <div class="toolbar">
          <NButton v-if="result.hasVideo" type="primary" :loading="saving === 'video'" @click="download('video')">下载视频</NButton>
          <NButton v-if="result.hasAudio" :loading="saving === 'audio'" @click="download('audio')">下载音频</NButton>
          <NButton v-if="result.imageCount" type="primary" :loading="saving === 'images'" @click="download('images')">下载图片</NButton>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: 12px; }
.card { display: flex; gap: 16px; align-items: flex-start; }
.thumb { width: 180px; height: 240px; object-fit: cover; border-radius: 8px; background: #eee; }
.meta { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.title { margin: 0; font-size: 18px; font-weight: 700; line-height: 1.4; }
.sub { margin: 0; color: #64748b; display: flex; gap: 10px; flex-wrap: wrap; }
.miss { margin: 0; color: #d03050; }
</style>
