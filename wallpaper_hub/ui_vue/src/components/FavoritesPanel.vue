<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { NButton, NCheckbox, NInput, NInputNumber, NSelect, NSwitch, useMessage } from "naive-ui";
import axios from "axios";
import LazyThumb from "@/components/LazyThumb.vue";
import * as api from "@/api/client";
import { useAppStore } from "@/stores/app";
import type { WallpaperItem } from "@/types";

interface FavoriteItem extends WallpaperItem {
  groups: string[];
  downloaded?: boolean;
  path?: string;
}

interface FavoriteGroup {
  id: string;
  name: string;
  rotation: {
    enabled: boolean;
    minutes: number;
    start_hour: number;
    end_hour: number;
  };
}

const emit = defineEmits<{
  preview: [item: WallpaperItem];
  download: [item: WallpaperItem];
  desktop: [item: WallpaperItem];
}>();

const store = useAppStore();
const message = useMessage();
const groups = ref<FavoriteGroup[]>([]);
const items = ref<FavoriteItem[]>([]);
const activeGroup = ref("default");
const newGroup = ref("");
const background = ref(true);
const loading = ref(false);
const changing = ref(false);
const rotationError = ref("");

const visible = computed(() => items.value.filter((item) => item.groups?.includes(activeGroup.value)));
const current = computed(() => groups.value.find((group) => group.id === activeGroup.value) || null);
const groupOptions = computed(() => groups.value.map((group) => ({ label: group.name, value: group.id })));

function thumbOf(item: FavoriteItem) {
  if (item.path) return api.localUrl(item.path);
  return api.imageSrc(item.thumb || item.url);
}

function showError(error: unknown, fallback: string) {
  const detail = axios.isAxiosError(error) ? error.response?.data?.detail : null;
  message.error(typeof detail === "string" && detail ? `${fallback}：${detail}` : fallback);
}

async function reload() {
  loading.value = true;
  try {
    const { data } = await axios.get<{ groups: FavoriteGroup[]; items: FavoriteItem[] }>("/api/favorites");
    groups.value = data.groups;
    items.value = data.items;
    if (!groups.value.some((group) => group.id === activeGroup.value)) activeGroup.value = "default";
    await store.loadFavoriteIds();
    const bg = await axios.get<{ enabled: boolean }>("/api/background");
    background.value = bg.data.enabled;
    const rotation = await axios.get<{ last_error?: string }>("/api/rotation");
    rotationError.value = rotation.data.last_error || "";
  } catch (error) {
    showError(error, "读取收藏失败");
  } finally {
    loading.value = false;
  }
}

async function createGroup() {
  const name = newGroup.value.trim();
  if (!name) return;
  try {
    const { data } = await axios.post<FavoriteGroup>("/api/favorites/groups", { name });
    newGroup.value = "";
    activeGroup.value = data.id;
    await reload();
  } catch (error) {
    showError(error, "新建分组失败");
  }
}

async function removeGroup() {
  if (!current.value || current.value.id === "default") return;
  try {
    await axios.delete(`/api/favorites/groups/${current.value.id}`);
    activeGroup.value = "default";
    await reload();
  } catch (error) {
    showError(error, "删除分组失败");
  }
}

async function saveRotation() {
  if (!current.value) return;
  const rotation = current.value.rotation;
  try {
    await axios.post(`/api/favorites/groups/${current.value.id}/rotation`, {
      enabled: rotation.enabled,
      minutes: rotation.minutes,
      start_hour: rotation.start_hour,
      end_hour: rotation.end_hour,
      favorites_only: false,
    });
    message.success(rotation.enabled ? "这个分组的定时轮换已开启，正在更换桌面" : "这个分组的定时轮换已关闭");
    await reload();
  } catch (error) {
    showError(error, "保存轮换失败");
  }
}

async function rotateNow() {
  if (changing.value) return;
  changing.value = true;
  try {
    if (!current.value?.rotation.enabled) {
      message.warning("请先开启并保存这个分组的定时轮换");
      return;
    }
    await axios.post("/api/rotation/next");
    message.success("已更换桌面壁纸");
    rotationError.value = "";
  } catch (error) {
    showError(error, "更换壁纸失败");
  } finally {
    changing.value = false;
  }
}

async function saveBackground(value: boolean) {
  try {
    const { data } = await axios.post<{ enabled: boolean }>("/api/background", { enabled: value });
    background.value = data.enabled;
    message.success(value ? "关闭窗口后会继续在后台运行" : "关闭窗口后会退出程序");
  } catch (error) {
    showError(error, "保存后台设置失败");
  }
}

async function moveItem(item: FavoriteItem, groupId: string) {
  try {
    await axios.post(`/api/favorites/${encodeURIComponent(item.id)}/groups`, { group_ids: [groupId] });
    await reload();
  } catch (error) {
    showError(error, "调整分组失败");
  }
}

async function removeItem(item: FavoriteItem) {
  try {
    await axios.delete(`/api/favorites/${encodeURIComponent(item.id)}`);
    await reload();
  } catch (error) {
    showError(error, "取消收藏失败");
  }
}

async function setDesktop(item: FavoriteItem) {
  try {
    const { data } = await axios.post<{ path: string }>(`/api/favorites/${encodeURIComponent(item.id)}/desktop`);
    message.success(data.path ? `已设为桌面：${data.path}` : "已设为桌面壁纸");
    await reload();
  } catch (error) {
    showError(error, "设为桌面失败");
  }
}

async function downloadItem(item: FavoriteItem) {
  if (item.downloaded) {
    message.success("这张壁纸已经在本机");
    return;
  }
  try {
    await axios.post(`/api/favorites/${encodeURIComponent(item.id)}/download`);
    store.startDlPoll();
    message.success("已加入下载队列");
  } catch (error) {
    showError(error, "下载失败");
  }
}

function asWallpaper(item: FavoriteItem): WallpaperItem {
  if (item.path) {
    return {
      ...item,
      source: "local",
      thumb: api.localUrl(item.path),
      url: api.localUrl(item.path),
      path: item.path,
    };
  }
  return item;
}

onMounted(reload);
watch(() => store.dl.finish_id, () => { void reload(); });
defineExpose({ reload });
</script>

<template>
  <section class="favorites">
    <div class="toolbar">
      <NSelect v-model:value="activeGroup" :options="groupOptions" class="group-select" />
      <NInput v-model:value="newGroup" placeholder="新分组名称" class="group-name" @keyup.enter="createGroup" />
      <NButton @click="createGroup">新建分组</NButton>
      <NButton :disabled="activeGroup === 'default'" @click="removeGroup">删除分组</NButton>
      <div class="grow" />
      <label class="bg">
        <NSwitch :value="background" @update:value="saveBackground" />
        关闭窗口后后台运行
      </label>
    </div>

    <div v-if="current" class="rotation">
      <NCheckbox v-model:checked="current.rotation.enabled">定时轮换这个分组</NCheckbox>
      <span>每</span>
      <NInputNumber v-model:value="current.rotation.minutes" :min="1" :max="1440" size="small" />
      <span>分钟</span>
      <span>从</span>
      <NInputNumber v-model:value="current.rotation.start_hour" :min="0" :max="23" size="small" />
      <span>点到</span>
      <NInputNumber v-model:value="current.rotation.end_hour" :min="0" :max="24" size="small" />
      <span>点</span>
      <NButton size="small" type="primary" @click="saveRotation">保存轮换</NButton>
      <NButton size="small" :loading="changing" @click="rotateNow">立即换一张</NButton>
      <span class="hint">开启后会马上换一张，之后按间隔继续换。未下载的收藏会先下载。起止小时相同表示全天。</span>
      <span v-if="rotationError" class="hint">上次轮换失败：{{ rotationError }}</span>
    </div>

    <p v-if="loading" class="muted">正在加载收藏…</p>
    <p v-else-if="!visible.length" class="muted">这个分组还没有壁纸。在浏览页点“收藏”即可加入。</p>
    <div v-else class="grid">
      <article v-for="item in visible" :key="item.id" class="card">
        <LazyThumb
          :src="thumbOf(item)"
          :alt="item.title"
          :width="item.width"
          :height="item.height"
          @click="emit('preview', asWallpaper(item))"
        />
        <div class="meta">
          <div class="name" :title="item.title">{{ item.title || item.id }}</div>
          <div class="row">
            <span>{{ item.downloaded ? "已下载" : "未下载" }}</span>
            <span v-if="item.width">{{ item.width }}×{{ item.height }}</span>
          </div>
          <div class="actions">
            <NButton size="tiny" @click="emit('preview', asWallpaper(item))">预览</NButton>
            <NButton size="tiny" @click="downloadItem(item)">下载</NButton>
            <NButton size="tiny" @click="setDesktop(item)">设桌面</NButton>
            <NSelect
              size="tiny"
              :value="item.groups[0]"
              :options="groupOptions"
              class="move"
              @update:value="(value: string) => moveItem(item, value)"
            />
            <NButton size="tiny" @click="removeItem(item)">取消收藏</NButton>
          </div>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.favorites { padding: 4px 2px 24px; }
.toolbar, .rotation, .row, .actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.toolbar, .rotation { margin-bottom: 12px; }
.group-select { width: 180px; }
.group-name { width: 160px; }
.grow { flex: 1; }
.bg { display: flex; align-items: center; gap: 8px; color: #4c1d95; font-size: 13px; }
.hint, .muted { color: #6b7280; font-size: 12px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
.card { background: #fff; border-radius: 12px; overflow: hidden; box-shadow: 0 1px 2px rgba(76, 29, 149, 0.08); }
.meta { padding: 8px 10px 10px; }
.name { font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.row { margin-top: 4px; color: #6b7280; font-size: 12px; }
.actions { margin-top: 8px; }
.move { width: 120px; }
</style>
