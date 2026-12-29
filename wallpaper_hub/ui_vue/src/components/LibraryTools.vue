<script setup lang="ts">
import { onMounted, ref } from "vue";
import { NButton, NCheckbox, NInputNumber, useMessage } from "naive-ui";
import axios from "axios";

defineProps<{ favoritesOnly: boolean }>();
const emit = defineEmits<{
  "update:favoritesOnly": [value: boolean];
  refresh: [];
}>();

interface Rotation<T = number> {
  enabled: boolean;
  minutes: T;
  start_hour: T;
  end_hour: T;
  favorites_only: boolean;
}

const message = useMessage();
const expanded = ref(false);
const indexing = ref<"import" | "rebuild" | null>(null);
const changing = ref<"next" | "restore" | null>(null);
const loading = ref(false);
const saving = ref(false);
const rotation = ref<Rotation<number | null> | null>(null);

function showError(error: unknown, fallback: string) {
  const detail = axios.isAxiosError(error) ? error.response?.data?.detail : null;
  message.error(typeof detail === "string" && detail ? `${fallback}：${detail}` : fallback);
}

async function indexLibrary(action: "import" | "rebuild") {
  if (indexing.value) return;
  indexing.value = action;
  try {
    let path = "";
    if (action === "import") {
      const { data } = await axios.post<{ path: string | null }>("/api/dialog/folder");
      // 空路径会触发重建，取消选择时必须直接返回。
      if (!data.path?.trim()) return;
      path = data.path;
    }
    const { data } = await axios.post<{ imported: number; skipped: number; failed: number }>("/api/library/import", { path });
    emit("refresh");
    const summary = `新增 ${data.imported} 张，跳过 ${data.skipped} 张，失败 ${data.failed} 张`;
    if (data.failed) message.warning(summary);
    else message.success(summary);
  } catch (error) {
    showError(error, action === "import" ? "导入文件夹失败" : "重建索引失败");
  } finally {
    indexing.value = null;
  }
}

async function loadRotation() {
  if (loading.value) return;
  loading.value = true;
  try {
    const { data } = await axios.get<Rotation>("/api/rotation");
    rotation.value = data;
  } catch (error) {
    showError(error, "读取轮换设置失败");
  } finally {
    loading.value = false;
  }
}

async function saveRotation() {
  if (!rotation.value || saving.value) return;
  const { start_hour, end_hour, minutes, enabled, favorites_only } = rotation.value;
  if (start_hour === null || end_hour === null || minutes === null) {
    message.warning("请填写完整的开始小时、结束小时和分钟间隔");
    return;
  }
  saving.value = true;
  try {
    await axios.post("/api/rotation", { enabled, minutes, start_hour, end_hour, favorites_only });
    message.success("离线轮换设置已保存");
  } catch (error) {
    showError(error, "保存轮换设置失败");
  } finally {
    saving.value = false;
  }
}

async function changeWallpaper(action: "next" | "restore") {
  if (changing.value) return;
  changing.value = action;
  try {
    await axios.post(`/api/rotation/${action}`);
    message.success(action === "next" ? "已更换壁纸" : "已恢复上张壁纸");
    emit("refresh");
  } catch (error) {
    showError(error, action === "next" ? "更换壁纸失败" : "恢复上张壁纸失败");
  } finally {
    changing.value = null;
  }
}

onMounted(loadRotation);
</script>

<template>
  <section class="library-tools" aria-label="本机图库工具">
    <div class="tool-row">
      <NButton
        size="small" type="primary" secondary
        :loading="indexing === 'import'" :disabled="!!indexing"
        @click="indexLibrary('import')"
      >
        导入本地文件夹
      </NButton>
      <NButton
        size="small" :loading="indexing === 'rebuild'" :disabled="!!indexing"
        @click="indexLibrary('rebuild')"
      >
        重建下载目录索引
      </NButton>
      <NCheckbox
        size="small" :checked="favoritesOnly"
        @update:checked="emit('update:favoritesOnly', $event)"
      >
        只看收藏
      </NCheckbox>
      <NButton
        size="small" type="primary" text :aria-expanded="expanded"
        @click="expanded = !expanded"
      >
        离线轮换设置 {{ expanded ? "▴" : "▾" }}
      </NButton>
      <NButton
        size="small" :loading="changing === 'next'" :disabled="!!changing || saving"
        @click="changeWallpaper('next')"
      >
        立即换一张
      </NButton>
      <NButton
        size="small" :loading="changing === 'restore'" :disabled="!!changing || saving"
        @click="changeWallpaper('restore')"
      >
        恢复上张
      </NButton>
    </div>
    <div v-if="expanded" class="tool-row rotation">
      <span v-if="loading">正在读取轮换设置…</span>
      <NButton v-else-if="!rotation" size="small" @click="loadRotation">重新读取轮换设置</NButton>
      <template v-else>
        <NCheckbox v-model:checked="rotation.enabled" size="small" :disabled="saving">
          启用轮换
        </NCheckbox>
        <label class="field">
          开始小时
          <NInputNumber
            v-model:value="rotation.start_hour" size="small" :disabled="saving"
            :min="0" :max="23" :precision="0" placeholder="0–23"
          />
        </label>
        <label class="field">
          结束小时
          <NInputNumber
            v-model:value="rotation.end_hour" size="small" :disabled="saving"
            :min="0" :max="24" :precision="0" placeholder="0–24"
          />
        </label>
        <label class="field">
          间隔（分钟）
          <NInputNumber
            v-model:value="rotation.minutes" size="small" :disabled="saving"
            :min="1" :max="1440" :precision="0" placeholder="分钟"
          />
        </label>
        <NCheckbox v-model:checked="rotation.favorites_only" size="small" :disabled="saving">
          仅轮换收藏
        </NCheckbox>
        <NButton size="small" type="primary" :loading="saving" :disabled="!!changing" @click="saveRotation">
          保存设置
        </NButton>
      </template>
      <span class="hint">离线轮换仅在客户端运行时有效</span>
    </div>
  </section>
</template>

<style scoped>
.library-tools {
  min-width: 0;
  font-size: 12px;
  color: #5b21b6;
}
.tool-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.rotation {
  margin-top: 8px;
  padding: 8px 10px;
  background: #f5f3ff;
  border: 1px solid #eadff7;
  border-radius: 10px;
}
.field {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.rotation .n-input-number {
  width: 98px;
}
.hint {
  color: #6b7280;
}
</style>
