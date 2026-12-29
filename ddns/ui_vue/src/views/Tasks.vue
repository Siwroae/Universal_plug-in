<script setup lang="ts">
import { ref, h, computed, watch, onMounted } from "vue";
import {
  NCard, NDataTable, NButton, NSpace, NModal, NTag,
  NIcon, NPopconfirm, NText, NTooltip, NEmpty, NSpin, useMessage,
} from "naive-ui";
import {
  AddOutline, PlayOutline, TrashOutline, PencilOutline,
  SettingsOutline, PlayCircleOutline, StopCircleOutline,
} from "@vicons/ionicons5";
import { useAppStore } from "@/stores/app";
import TaskDialog from "@/components/TaskDialog.vue";
import SettingsPanel from "@/components/SettingsPanel.vue";
import type { DataTableColumns } from "naive-ui";
import type { TaskItem, ProviderInfo } from "@/api/client";

const store = useAppStore();
const message = useMessage();
const showDialog = ref(false);
const showSettings = ref(false);
const editingTask = ref<TaskItem | null>(null);
const runningId = ref<string | null>(null);
const settingsKey = ref(0);
const onboardingMode = ref(false);
const onboardingPrompted = ref(false);

const hasTasks = computed(() => store.tasks.length > 0);

async function handleStartService() {
  try {
    await store.doStartService();
    message.success("服务已启动");
  } catch (e: any) {
    message.error(e?.response?.data?.detail || "启动失败");
  }
}

async function handleStopService() {
  try {
    await store.doStopService();
    message.success("服务已停止");
  } catch (e: any) {
    message.error(e?.response?.data?.detail || "停止失败");
  }
}

function statusTone(text: string): "success" | "warning" | "error" | "default" {
  const t = (text || "").toLowerCase();
  if (!text) return "default";
  if (t.includes("失败") || t.includes("无效") || t.includes("错误") || t.includes("error")) return "error";
  if (t.includes("未变化") || t.includes("跳过")) return "warning";
  if (t.includes("更新") || t.includes("创建") || t.includes("成功")) return "success";
  return "default";
}

const columns = computed<DataTableColumns<TaskItem>>(() => [
  { title: "任务名称", key: "name", width: 150, ellipsis: { tooltip: true } },
  {
    title: "服务商", key: "provider", width: 120,
    render(row: TaskItem) {
      const p = store.providers.find((x: ProviderInfo) => x.name === row.provider);
      return h(NTag, { size: "small", bordered: false, type: "info" }, {
        default: () => p?.display_name ?? row.provider,
      });
    },
  },
  {
    title: "频率", key: "interval", width: 90,
    render(row: TaskItem) {
      const labels: Record<number, string> = {
        60: "1 分钟", 300: "5 分钟", 600: "10 分钟", 1800: "30 分钟", 3600: "1 小时",
      };
      return labels[row.interval] || `${row.interval}s`;
    },
  },
  {
    title: "状态", key: "enabled", width: 78,
    render(row: TaskItem) {
      return h(NTag, {
        type: row.enabled ? "success" : "default",
        size: "small",
        round: true,
        bordered: false,
      }, { default: () => (row.enabled ? "启用" : "停用") });
    },
  },
  {
    title: "当前 IP", key: "last_ip", width: 140,
    render(row: TaskItem) {
      return h("span", { class: "mono-cell" }, row.last_ip || "—");
    },
  },
  { title: "最后更新", key: "last_update", width: 150,
    render(row: TaskItem) {
      return row.last_update || "—";
    },
  },
  {
    title: "最新结果", key: "last_status", minWidth: 180, ellipsis: { tooltip: true },
    render(row: TaskItem) {
      const tone = statusTone(row.last_status);
      return h(NText, { type: tone === "default" ? undefined : tone, depth: tone === "default" ? 3 : undefined }, {
        default: () => row.last_status || "—",
      });
    },
  },
  {
    title: "操作", key: "actions", width: 148, fixed: "right" as const,
    render(row: TaskItem) {
      return h(NSpace, { size: 4 }, {
        default: () => [
          h(NTooltip, null, {
            trigger: () => h(NButton, {
              size: "tiny",
              type: "primary",
              secondary: true,
              loading: runningId.value === row.id,
              onClick: () => runTask(row),
            }, { icon: () => h(NIcon, null, { default: () => h(PlayOutline) }) }),
            default: () => "立即执行",
          }),
          h(NTooltip, null, {
            trigger: () => h(NButton, {
              size: "tiny",
              secondary: true,
              onClick: () => openEdit(row),
            }, { icon: () => h(NIcon, null, { default: () => h(PencilOutline) }) }),
            default: () => "编辑",
          }),
          h(NPopconfirm, { onPositiveClick: () => deleteTask(row) }, {
            trigger: () => h(NButton, { size: "tiny", secondary: true, type: "error" }, {
              icon: () => h(NIcon, null, { default: () => h(TrashOutline) }),
            }),
            default: () => `确定删除「${row.name}」？`,
          }),
        ],
      });
    },
  },
]);

async function runTask(row: TaskItem) {
  runningId.value = row.id;
  try {
    await store.doRunTask(row.id);
    message.success(`已触发「${row.name}」`);
  } catch (e: any) {
    message.error(e?.response?.data?.detail || "执行失败");
  } finally {
    runningId.value = null;
  }
}

async function deleteTask(row: TaskItem) {
  try {
    await store.doDeleteTask(row.id);
    message.success("任务已删除");
  } catch (e: any) {
    message.error(e?.response?.data?.detail || "删除失败");
  }
}

function openCreate(onboarding = false) {
  editingTask.value = null;
  onboardingMode.value = onboarding;
  showDialog.value = true;
}

function openEdit(task: TaskItem) {
  editingTask.value = { ...task, config: { ...task.config } };
  onboardingMode.value = false;
  showDialog.value = true;
}

function openSettings() {
  settingsKey.value += 1;
  showSettings.value = true;
}

function onDialogClose() {
  showDialog.value = false;
  editingTask.value = null;
  onboardingMode.value = false;
}

async function onDialogSave(data: Partial<TaskItem> & { runAfterSave?: boolean }) {
  const { runAfterSave, ...taskData } = data;
  const isEdit = !!editingTask.value?.id;
  try {
    if (isEdit) {
      await store.doUpdateTask(editingTask.value!.id, taskData);
    } else {
      const created = await store.doCreateTask(taskData);
      if (runAfterSave && created?.id) {
        try {
          await store.doRunTask(created.id);
          message.success("任务已创建并立即执行");
        } catch {
          message.warning("任务已创建，但立即执行失败，请稍后在列表中重试");
        }
      } else {
        message.success("任务已创建");
      }
    }
    showDialog.value = false;
    editingTask.value = null;
    onboardingMode.value = false;
    if (isEdit) {
      message.success("任务已更新");
    }
  } catch (e: any) {
    const detail = e?.response?.data?.detail;
    message.error(typeof detail === "string" ? detail : "保存失败，请重试");
  }
}

function maybeShowOnboarding() {
  if (onboardingPrompted.value || store.loading || store.tasks.length > 0) return;
  onboardingPrompted.value = true;
  openCreate(true);
}

onMounted(() => {
  maybeShowOnboarding();
});

watch(
  () => [store.tasks.length, store.loading] as const,
  () => maybeShowOnboarding(),
);
</script>

<template>
  <NCard class="panel-card tasks-card" size="small" :bordered="false">
    <template #header>
      <div class="tasks-header">
        <div>
          <NText strong class="section-title">任务列表</NText>
          <NText depth="3" class="section-desc">按间隔检测公网 IP 并同步到 DNS</NText>
        </div>
        <NSpace v-if="hasTasks" :size="8" wrap>
          <NButton size="small" secondary @click="openSettings">
            <template #icon><NIcon><SettingsOutline /></NIcon></template>
            偏好设置
          </NButton>
          <NButton
            size="small"
            secondary
            type="success"
            :disabled="store.serviceRunning"
            @click="handleStartService"
          >
            <template #icon><NIcon><PlayCircleOutline /></NIcon></template>
            启动
          </NButton>
          <NButton
            size="small"
            secondary
            type="warning"
            :disabled="!store.serviceRunning"
            @click="handleStopService"
          >
            <template #icon><NIcon><StopCircleOutline /></NIcon></template>
            停止
          </NButton>
          <NButton type="primary" size="small" @click="openCreate(false)">
            <template #icon><NIcon><AddOutline /></NIcon></template>
            添加任务
          </NButton>
        </NSpace>
      </div>
    </template>

    <div v-if="store.loading" class="tasks-loading">
      <NSpin size="medium" />
    </div>

    <NDataTable
      v-else-if="hasTasks"
      :columns="columns"
      :data="store.tasks"
      :bordered="false"
      :single-line="false"
      size="small"
      class="tasks-table"
      :row-key="(r: TaskItem) => r.id"
    />

    <div v-else class="empty-state">
      <NEmpty description="还没有 DDNS 任务，创建后会自动检测公网 IP 并同步到 DNS">
        <template #icon>
          <div class="empty-illus" aria-hidden="true">+</div>
        </template>
        <template #extra>
          <NButton type="primary" size="medium" @click="openCreate(true)">
            <template #icon><NIcon><AddOutline /></NIcon></template>
            创建第一个任务
          </NButton>
        </template>
      </NEmpty>
    </div>
  </NCard>

  <NModal
    v-model:show="showDialog"
    preset="card"
    :title="editingTask ? '编辑任务' : onboardingMode ? '创建第一个 DDNS 任务' : '新增任务'"
    class="ddns-modal"
    style="width:640px;max-height:80vh"
    :mask-closable="false"
  >
    <TaskDialog
      :key="editingTask?.id || (onboardingMode ? 'onboarding' : 'new-task')"
      :task="editingTask"
      :providers="store.providers"
      :onboarding="onboardingMode && !editingTask"
      @save="onDialogSave"
      @cancel="onDialogClose"
    />
  </NModal>

  <NModal
    v-model:show="showSettings"
    preset="card"
    title="偏好设置"
    class="ddns-modal"
    style="width:520px"
  >
    <SettingsPanel
      :key="settingsKey"
      :settings="store.settings"
      @save="showSettings = false"
      @cancel="showSettings = false"
    />
  </NModal>
</template>

<style scoped>
.tasks-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.section-title {
  display: block;
  font-size: 16px;
}
.section-desc {
  display: block;
  margin-top: 2px;
  font-size: 12px;
}
.tasks-table :deep(.mono-cell) {
  font-family: var(--ddns-mono);
  font-size: 12px;
  letter-spacing: -0.02em;
}
.tasks-loading {
  display: flex;
  justify-content: center;
  padding: 48px 0;
}
.empty-state {
  padding: 32px 16px 24px;
}
.empty-illus {
  width: 52px;
  height: 52px;
  border-radius: 16px;
  display: grid;
  place-items: center;
  font-size: 26px;
  font-weight: 600;
  color: #0f766e;
  background: rgba(15, 118, 110, 0.08);
}
</style>

<style>
.ddns-modal.n-card {
  border-radius: 18px !important;
}
</style>
