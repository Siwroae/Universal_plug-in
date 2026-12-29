<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import {
  NButton,
  NCheckbox,
  NCollapse,
  NCollapseItem,
  NEmpty,
  NInput,
  NInputNumber,
  NProgress,
  NRadioButton,
  NRadioGroup,
  NSelect,
  NSlider,
  NSkeleton,
  NSpace,
  NSpin,
  NTag,
  useMessage,
} from "naive-ui";
import { useAppStore } from "@/stores/app";
import type { TaskType } from "@/types";

const store = useAppStore();
const message = useMessage();

const settingsOpen = ref(false);
const listOpen = ref(true);
const windowWidth = ref(typeof window !== "undefined" ? window.innerWidth : 1280);
const isNarrow = computed(() => windowWidth.value < 1080);
const isCompact = computed(() => windowWidth.value < 720);

const progressPct = computed(() => store.progressPct);
const progressLabel = computed(() => {
  const j = store.job;
  if (!j) return "";
  const done = j.success + j.failed_count;
  const base = `${done}/${j.total}`;
  if (j.detail) return `${base} · ${j.detail}`;
  if (j.current_name) return `${base} · ${j.current_name}`;
  return base;
});

const modelOptions = computed(() =>
  store.models.map((m) => ({
    label: `${m.name}${m.ready ? "" : "（未下载）"}`,
    value: m.id,
  })),
);

const scale4Disabled = computed(() => (store.selectedModel?.scale || 4) < 4);

const faceRestorerOptions = computed(() =>
  store.faceRestorers.map((r) => ({
    label: `${r.name}${r.ready ? "" : "（未下载）"}`,
    value: r.id,
    disabled: !r.ready,
  })),
);

const filterOptions = computed(() =>
  store.filters.map((f) => ({
    label: `${f.name}${f.desc ? ` · ${f.desc}` : ""}`,
    value: f.id,
  })),
);

const formatOptions = [
  { label: "保持原格式", value: "keep" },
  { label: "PNG", value: "png" },
  { label: "JPEG", value: "jpeg" },
  { label: "WebP", value: "webp" },
  { label: "BMP", value: "bmp" },
  { label: "TIFF", value: "tiff" },
];

const resizeModeOptions = [
  { label: "不调整尺寸", value: "none" },
  { label: "指定宽高", value: "exact" },
  { label: "适应范围", value: "fit" },
  { label: "填充裁切", value: "fill" },
  { label: "按比例缩放", value: "scale" },
  { label: "限制最长边", value: "max" },
];

const cropModeOptions = [
  { label: "不裁剪", value: "none" },
  { label: "按比例居中裁剪", value: "ratio" },
];

const canStart = computed(
  () => !store.job?.running && store.images.length > 0 && store.outputDir.trim().length > 0,
);

function statusColor(status?: string) {
  switch (status) {
    case "done":
      return "success";
    case "running":
      return "info";
    case "error":
      return "error";
    case "skipped":
      return "warning";
    default:
      return "default";
  }
}

function selectTask(task: TaskType) {
  store.onTaskTypeChange(task);
}

async function onStart() {
  if (!store.images.length) {
    message.warning("请先添加图片");
    return;
  }
  if (!store.outputDir.trim()) {
    message.warning("请指定输出目录");
    return;
  }
  try {
    await store.runProcess();
    message.success(store.taskType === "upscale" && !store.modelReady ? "已开始处理，将自动下载模型" : "已开始处理");
  } catch (e: unknown) {
    message.error(e instanceof Error ? e.message : "启动失败");
  }
}

async function onPreview() {
  if (!store.selectedPath) {
    message.warning("请先选择一张图片");
    return;
  }
  if (store.taskType === "upscale" && !store.modelReady) {
    message.error("AI 模型未就绪");
    return;
  }
  try {
    await store.refreshCompare();
    if (!store.compareResult) message.warning("预览失败，请查看日志或重试");
    else if (store.compareNote) message.info(store.compareNote);
  } catch (e: unknown) {
    message.error(e instanceof Error ? e.message : "预览失败");
  }
}

function isTypingTarget(target: EventTarget | null) {
  const el = target as HTMLElement | null;
  if (!el) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || el.isContentEditable;
}

function onKeydown(e: KeyboardEvent) {
  if (isTypingTarget(e.target)) return;

  if (e.key === "Enter") {
    if (canStart.value) {
      e.preventDefault();
      void onStart();
    }
    return;
  }

  if (e.key === "Escape") {
    if (settingsOpen.value) {
      e.preventDefault();
      settingsOpen.value = false;
    }
    return;
  }

  if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
    if (store.selectedPath && store.canPrev) {
      e.preventDefault();
      store.selectPrev();
    }
    return;
  }

  if (e.key === "ArrowRight" || e.key === "ArrowDown") {
    if (store.selectedPath && store.canNext) {
      e.preventDefault();
      store.selectNext();
    }
  }
}

function onResize() {
  windowWidth.value = window.innerWidth;
  if (!isNarrow.value) {
    settingsOpen.value = false;
    listOpen.value = true;
  }
}

let wasJobRunning = false;
watch(
  () => store.job?.running,
  (running) => {
    if (wasJobRunning && !running && store.job?.result != null) {
      const j = store.job;
      const r = j.result!;
      if (r.cancelled) {
        message.warning(`已取消：成功 ${j.success}，失败 ${j.failed_count}`);
      } else if (r.error) {
        message.error(`${r.error}（成功 ${j.success}，失败 ${j.failed_count}）`);
      } else {
        message.success(`处理完成：成功 ${j.success}，失败 ${j.failed_count}`);
      }
    }
    wasJobRunning = !!running;
  },
);

onMounted(() => {
  store.startRealtime();
  store.loadModels();
  store.loadFilters();
  window.addEventListener("resize", onResize);
  window.addEventListener("keydown", onKeydown);
});

onUnmounted(() => {
  window.removeEventListener("resize", onResize);
  window.removeEventListener("keydown", onKeydown);
});
</script>

<template>
  <div class="page">
    <div v-if="store.job?.running" class="banner">
      <div class="banner-row">
        <span>处理进度 {{ progressPct }}% · {{ progressLabel }}</span>
        <NButton
          size="tiny"
          secondary
          :disabled="store.job.phase === 'cancelling'"
          @click="store.stopProcess()"
        >
          {{ store.job.phase === "cancelling" ? "取消中…" : "取消" }}
        </NButton>
      </div>
      <NProgress type="line" :percentage="progressPct" :show-indicator="false" status="success" />
    </div>

    <div v-if="store.modelsLoadFailed" class="model-banner">
      <div class="model-banner-text">
        <strong>模型检测失败</strong>
        <span>无法加载 AI 模型列表，增强功能可能不可用。</span>
      </div>
      <NButton size="small" type="warning" @click="store.loadModels()">重新检测模型</NButton>
    </div>

    <header class="header">
      <div class="brand">
        <div class="logo">IS</div>
        <div>
          <div class="title">Image Studio</div>
          <div class="sub">基础处理 · AI 增强 · 清晰工作流</div>
        </div>
      </div>
      <NSpace class="header-actions" :wrap="isCompact">
        <NButton v-if="isNarrow" quaternary @click="listOpen = !listOpen">
          {{ listOpen ? "隐藏列表" : "显示列表" }}
        </NButton>
        <NButton v-if="isNarrow" quaternary @click="settingsOpen = true">设置</NButton>
        <NButton @click="store.pickFiles()">添加文件</NButton>
        <NButton @click="store.pickInputFolder()">扫描目录</NButton>
        <NButton quaternary :disabled="!store.images.length" @click="store.clearImages()">清空</NButton>
        <NButton
          type="primary"
          :loading="store.busy"
          :disabled="!canStart"
          @click="onStart"
        >
          开始处理
        </NButton>
      </NSpace>
    </header>

    <div
      v-if="isNarrow && settingsOpen"
      class="settings-backdrop"
      @click="settingsOpen = false"
    />

    <main
      class="grid"
      :class="{
        'list-open': listOpen || !isNarrow,
        'settings-open': settingsOpen && isNarrow,
      }"
    >
      <section v-show="listOpen || !isNarrow" class="panel list-panel">
        <div class="panel-head">
          <span>图片列表 ({{ store.images.length }})</span>
          <NCheckbox v-model:checked="store.recursive" size="small">含子目录</NCheckbox>
        </div>
        <div v-if="store.scanning" class="scan-state">
          <NProgress type="line" :percentage="100" :show-indicator="false" processing />
          <div class="scan-hint">正在扫描图片…</div>
          <div class="skeleton-list">
            <NSkeleton v-for="n in 6" :key="n" text :repeat="1" />
          </div>
        </div>
        <div v-else-if="!store.images.length" class="empty-wrap">
          <NEmpty description="还没有图片" size="small">
            <template #extra>
              <NSpace justify="center">
                <NButton type="primary" @click="store.pickFiles()">添加文件</NButton>
                <NButton @click="store.pickInputFolder()">扫描目录</NButton>
              </NSpace>
            </template>
          </NEmpty>
        </div>
        <ul v-else class="file-list">
          <li
            v-for="img in store.images"
            :key="img.path"
            :class="{ active: img.path === store.selectedPath }"
            @click="store.selectImage(img.path)"
          >
            <div class="name">{{ img.name }}</div>
            <div class="meta">
              {{ img.width }}×{{ img.height }} · {{ store.formatSize(img.size_bytes) }}
              <NTag
                v-if="store.job?.items?.[img.path]"
                size="tiny"
                :type="statusColor(store.job.items[img.path].status)"
                class="status-tag"
              >
                {{ store.job.items[img.path].status }}
              </NTag>
            </div>
          </li>
        </ul>
      </section>

      <section class="panel preview-panel">
        <div class="panel-head">
          <span>预览</span>
          <NSpace v-if="store.selected" size="small">
            <NButton size="tiny" :disabled="!store.canPrev" @click="store.selectPrev()">上一张</NButton>
            <NButton size="tiny" :disabled="!store.canNext" @click="store.selectNext()">下一张</NButton>
            <NButton
              size="tiny"
              type="primary"
              secondary
              :loading="store.loadingCompare"
              :disabled="!store.canPreview || !!store.job?.running"
              @click="onPreview"
            >
              试跑预览
            </NButton>
          </NSpace>
        </div>
        <div class="preview-body">
          <NSpin :show="store.loadingCompare">
            <div v-if="!store.selected" class="empty-wrap tall">
              <NEmpty description="选择一张图片">
                <template #extra>
                  <span class="hint-text">← → 方向键切换图片 · Enter 开始处理</span>
                </template>
              </NEmpty>
            </div>
            <div v-else class="compare" :class="{ stacked: isCompact }">
              <div class="compare-col">
                <div class="label">原图</div>
                <img
                  v-if="store.compareOriginal || store.previewUrl"
                  :src="store.compareOriginal || store.previewUrl"
                  alt="原图"
                />
              </div>
              <div class="compare-col">
                <div class="label">
                  {{ store.taskType === "upscale" ? `AI 增强 ×${store.effectiveScale}` : "基础处理预览" }}
                  {{ store.faceRestore && store.taskType === "upscale" ? " · 人脸修复" : "" }}
                  {{ store.realismEnable && store.taskType === "upscale" ? " · 真实感" : "" }}
                </div>
                <img v-if="store.compareResult" :src="store.compareResult" alt="结果" />
                <div v-else class="hint">
                  {{
                    store.loadingCompare
                      ? "正在生成预览…"
                      : store.canPreview
                        ? "点击右上角「试跑预览」查看效果"
                        : store.taskType === "upscale"
                          ? "AI 模型未下载，暂时无法预览"
                          : "请选择图片"
                  }}
                </div>
              </div>
            </div>
          </NSpin>
          <div v-if="store.compareNote" class="preview-note">{{ store.compareNote }}</div>
          <div v-if="store.selected" class="preview-info">
            {{ store.selected.name }} · {{ store.selected.width }}×{{ store.selected.height }}
            → 约 {{ store.estimatedOut }}
          </div>
        </div>
      </section>

      <section
        class="panel settings-panel"
        :class="{ open: settingsOpen || !isNarrow }"
      >
        <div class="panel-head">
          <span>任务与设置</span>
          <NButton v-if="isNarrow" quaternary size="tiny" @click="settingsOpen = false">关闭</NButton>
        </div>
        <div class="settings">
          <div class="section-label">任务类型</div>
          <div class="task-grid">
            <button
              class="task-card"
              :class="{ active: store.taskType === 'batch' }"
              type="button"
              @click="selectTask('batch')"
            >
              <span class="task-title">基础处理</span>
              <span class="task-desc">格式、尺寸、裁剪、滤镜</span>
            </button>
            <button
              class="task-card"
              :class="{ active: store.taskType === 'upscale' }"
              type="button"
              @click="selectTask('upscale')"
            >
              <span class="task-title">AI 增强</span>
              <span class="task-desc">超分、人脸、真实感</span>
            </button>
          </div>

          <div class="section-label">常用参数</div>

          <template v-if="store.taskType === 'batch'">
            <div class="field">
              <div class="label">尺寸调整</div>
              <NSelect v-model:value="store.resizeMode" :options="resizeModeOptions" />
            </div>
            <div class="field">
              <div class="label">滤镜</div>
              <NSelect v-model:value="store.filterId" :options="filterOptions" />
            </div>
            <div class="field">
              <div class="label">亮度 {{ store.brightness }}%</div>
              <NSlider v-model:value="store.brightness" :min="0" :max="200" :step="1" />
            </div>
            <div class="field">
              <div class="label">对比度 {{ store.contrast }}%</div>
              <NSlider v-model:value="store.contrast" :min="0" :max="200" :step="1" />
            </div>
            <div class="field">
              <div class="label">饱和度 {{ store.saturation }}%</div>
              <NSlider v-model:value="store.saturation" :min="0" :max="200" :step="1" />
            </div>
          </template>

          <template v-else>
            <div v-if="store.qualityHints.length" class="warn">
              <div v-for="hint in store.qualityHints" :key="hint">{{ hint }}</div>
            </div>
            <div class="field">
              <div class="label">模型</div>
              <NSelect :value="store.modelId" :options="modelOptions" @update:value="store.onModelChange" />
              <div v-if="!store.modelReady" class="warn">
                AI 模型未就绪。现在可直接点击「开始处理」，任务会先自动下载缺失模型。
              </div>
            </div>
            <div class="field">
              <div class="label">放大倍率</div>
              <NRadioGroup :value="store.scale" @update:value="store.onScaleChange">
                <NRadioButton :value="2">2×</NRadioButton>
                <NRadioButton :value="4" :disabled="scale4Disabled">4×</NRadioButton>
              </NRadioGroup>
              <div v-if="scale4Disabled" class="hint-text">当前「照片 x2」模型最高 2×，4× 请改选通用或动漫模型。</div>
            </div>
          </template>

          <div class="field">
            <div class="label">输出目录</div>
            <NSpace vertical style="width: 100%">
              <NInput v-model:value="store.outputDir" placeholder="选择或输入路径" />
              <NButton block secondary @click="store.pickOutputFolder()">浏览…</NButton>
            </NSpace>
          </div>
          <div class="two-col">
            <div class="field">
              <div class="label">格式</div>
              <NSelect v-model:value="store.outputFormat" :options="formatOptions" />
            </div>
            <div class="field">
              <div class="label">质量</div>
              <NInputNumber v-model:value="store.quality" :min="1" :max="100" style="width: 100%" />
            </div>
          </div>
          <div class="field">
            <div class="label">文件名后缀</div>
            <NInput v-model:value="store.nameSuffix" />
          </div>
          <div class="field">
            <NCheckbox v-model:checked="store.overwrite">覆盖已存在文件</NCheckbox>
          </div>

          <NCollapse :default-expanded-names="[]">
            <NCollapseItem title="高级选项" name="advanced">
              <template v-if="store.taskType === 'batch'">
                <div v-if="['exact', 'fit', 'fill'].includes(store.resizeMode)" class="two-col">
                  <div class="field">
                    <div class="label">宽度</div>
                    <NInputNumber v-model:value="store.width" :min="0" style="width: 100%" />
                  </div>
                  <div class="field">
                    <div class="label">高度</div>
                    <NInputNumber v-model:value="store.height" :min="0" style="width: 100%" />
                  </div>
                </div>
                <div v-if="store.resizeMode === 'scale'" class="field">
                  <div class="label">缩放比例 {{ store.resizeScale.toFixed(2) }}×</div>
                  <NSlider v-model:value="store.resizeScale" :min="0.1" :max="4" :step="0.05" />
                </div>
                <div v-if="store.resizeMode === 'max'" class="field">
                  <div class="label">最长边</div>
                  <NInputNumber v-model:value="store.maxSide" :min="0" :step="100" style="width: 100%" />
                </div>
                <div class="field">
                  <div class="label">裁剪</div>
                  <NSelect v-model:value="store.cropMode" :options="cropModeOptions" />
                </div>
                <div v-if="store.cropMode === 'ratio'" class="field">
                  <div class="label">裁剪比例</div>
                  <NInput v-model:value="store.cropRatio" placeholder="例如 1:1、4:3、16:9" />
                </div>
                <div class="field">
                  <div class="label">锐化 {{ store.sharpen }}%</div>
                  <NSlider v-model:value="store.sharpen" :min="0" :max="100" :step="1" />
                </div>
                <div class="field">
                  <NCheckbox v-model:checked="store.autoContrast">自动对比度</NCheckbox>
                </div>
                <div class="field">
                  <NCheckbox v-model:checked="store.keepExif">保留 EXIF</NCheckbox>
                </div>
              </template>

              <template v-else>
                <div class="field">
                  <div class="label">分块边长（0=自动）</div>
                  <NInputNumber v-model:value="store.tileSize" :min="0" :max="512" :step="32" style="width: 100%" />
                </div>
                <div class="field">
                  <div class="label">分块重叠</div>
                  <NInputNumber v-model:value="store.overlap" :min="0" :max="64" :step="4" style="width: 100%" />
                  <div class="hint-text">重叠越大越不容易出现接缝，默认 24；仍有横线时可试 32。</div>
                </div>
                <div class="field">
                  <div class="label">分块并发（0=自动）</div>
                  <NInputNumber v-model:value="store.tileWorkers" :min="0" :max="4" :step="1" style="width: 100%" />
                  <div class="hint-text">CPU 自动使用 2，GPU/DirectML 自动使用 1；大图显存不足时建议设为 1。</div>
                </div>

                <div class="field">
                  <NCheckbox
                    :checked="store.faceRestore"
                    :disabled="!store.faceRestoreReady"
                    @update:checked="store.onFaceRestoreChange"
                  >
                    人脸专用修复
                  </NCheckbox>
                  <div class="hint-text">
                    {{
                      store.selectedLooksClearPortrait
                        ? "当前是清晰人像，建议保持关闭，避免眼妆和睫毛被重绘。"
                        : "仅建议在糊脸、崩脸时开启；清晰头像和精细眼妆通常保持关闭更自然。"
                    }}
                  </div>
                  <div v-if="!store.faceRestoreReady" class="warn">人脸模型未就绪，功能会自动跳过</div>
                </div>
                <div class="field">
                  <div class="label">修复器</div>
                  <NSelect
                    :value="store.faceRestorer"
                    :options="faceRestorerOptions"
                    :disabled="!store.faceRestore || !store.faceRestoreReady"
                    @update:value="store.onFaceRestorerChange"
                  />
                </div>
                <div class="field">
                  <div class="label">修复强度 {{ Math.round(store.faceStrength * 100) }}%</div>
                  <NSlider
                    :value="store.faceStrength"
                    :min="0.1"
                    :max="0.8"
                    :step="0.05"
                    :disabled="!store.faceRestore || !store.faceRestoreReady"
                    @update:value="store.onFaceStrengthChange"
                  />
                </div>
                <div class="field" v-if="store.selectedFaceRestorer?.supports_fidelity">
                  <div class="label">保真度 {{ Math.round(store.faceFidelity * 100) }}%</div>
                  <NSlider
                    :value="store.faceFidelity"
                    :min="0.5"
                    :max="0.95"
                    :step="0.05"
                    :disabled="!store.faceRestore || !store.faceRestoreReady"
                    @update:value="store.onFaceFidelityChange"
                  />
                </div>
                <div class="field">
                  <div class="label">眼部保护 {{ Math.round(store.faceEyeProtect * 100) }}%</div>
                  <NSlider
                    :value="store.faceEyeProtect"
                    :min="0.5"
                    :max="0.98"
                    :step="0.02"
                    :disabled="!store.faceRestore || !store.faceRestoreReady"
                    @update:value="store.onFaceEyeProtectChange"
                  />
                </div>

                <div class="field">
                  <NCheckbox :checked="store.realismEnable" @update:checked="store.onRealismEnableChange">
                    减少 AI 感
                  </NCheckbox>
                  <div class="hint-text">只在皮肤中间调加轻微纹理，睫毛和高光区域不会加噪。</div>
                </div>
                <div class="field">
                  <div class="label">真实感强度 {{ Math.round(store.realismStrength * 100) }}%</div>
                  <NSlider
                    :value="store.realismStrength"
                    :min="0.1"
                    :max="0.8"
                    :step="0.05"
                    :disabled="!store.realismEnable"
                    @update:value="store.onRealismStrengthChange"
                  />
                </div>
                <div class="field">
                  <div class="label">微纹理 {{ Math.round(store.realismTexture * 100) }}%</div>
                  <NSlider
                    :value="store.realismTexture"
                    :min="0"
                    :max="0.8"
                    :step="0.05"
                    :disabled="!store.realismEnable"
                    @update:value="store.onRealismTextureChange"
                  />
                </div>
                <div class="field">
                  <div class="label">颗粒感 {{ Math.round(store.realismGrain * 100) }}%</div>
                  <NSlider
                    :value="store.realismGrain"
                    :min="0"
                    :max="0.8"
                    :step="0.05"
                    :disabled="!store.realismEnable"
                    @update:value="store.onRealismGrainChange"
                  />
                </div>
              </template>

              <div class="field">
                <div class="label">运行日志</div>
                <div class="logs">
                  <div v-for="(line, i) in store.job?.logs || []" :key="i">{{ line }}</div>
                  <div v-if="!store.job?.logs?.length" class="hint-text">暂无日志</div>
                </div>
              </div>
            </NCollapseItem>
          </NCollapse>
        </div>
      </section>
    </main>
  </div>
</template>

<style scoped>
.page {
  height: 100vh;
  display: flex;
  flex-direction: column;
  background:
    radial-gradient(900px 420px at 8% -12%, #dbeafe 0%, transparent 58%),
    radial-gradient(860px 420px at 110% 0%, #ccfbf1 0%, transparent 52%),
    #eef3f6;
}
.banner {
  padding: 8px 16px;
  background: #0f766e;
  color: #ecfdf5;
}
.model-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 16px;
  background: #fef3c7;
  border-bottom: 1px solid #fcd34d;
  color: #92400e;
  font-size: 13px;
}
.model-banner-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.model-banner-text strong {
  font-size: 14px;
  color: #78350f;
}
.banner-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
  font-size: 13px;
}
.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px;
  border-bottom: 1px solid #d8e6e8;
  background: rgba(255, 255, 255, 0.76);
  backdrop-filter: blur(10px);
  flex-wrap: wrap;
}
.header-actions {
  flex-shrink: 0;
}
.brand {
  display: flex;
  gap: 12px;
  align-items: center;
}
.logo {
  width: 42px;
  height: 42px;
  border-radius: 14px;
  background: linear-gradient(135deg, #0f766e, #2563eb);
  color: #fff;
  display: grid;
  place-items: center;
  font-size: 14px;
  font-weight: 800;
  letter-spacing: 0.5px;
}
.title {
  font-size: 18px;
  font-weight: 700;
  color: #102a43;
}
.sub {
  font-size: 12px;
  color: #64748b;
}
.grid {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 270px minmax(0, 1fr) 340px;
  gap: 12px;
  padding: 12px;
  overflow: hidden;
}
.panel {
  background: rgba(255, 255, 255, 0.9);
  border: 1px solid #d9e6ea;
  border-radius: 16px;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
  box-shadow: 0 18px 50px rgba(15, 23, 42, 0.06);
}
.panel-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 11px 13px;
  border-bottom: 1px solid #e8f0f2;
  font-size: 13px;
  font-weight: 650;
  color: #183b56;
  flex-shrink: 0;
}
.file-list {
  list-style: none;
  overflow: auto;
  flex: 1;
  margin: 0;
  padding: 0;
}
.file-list li {
  padding: 10px 12px;
  border-bottom: 1px solid #eef4f6;
  cursor: pointer;
}
.file-list li:hover {
  background: #f0fdfa;
}
.file-list li.active {
  background: #dbeafe;
}
.file-list .name {
  font-size: 13px;
  color: #183b56;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.file-list .meta {
  margin-top: 4px;
  font-size: 11px;
  color: #718096;
}
.status-tag {
  margin-left: 6px;
}
.scan-state {
  padding: 12px;
  flex: 1;
  overflow: hidden;
}
.scan-hint {
  margin: 10px 0;
  font-size: 12px;
  color: #64748b;
  text-align: center;
}
.skeleton-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-top: 8px;
}
.preview-body {
  flex: 1;
  min-height: 0;
  padding: 12px;
  overflow: auto;
}
.compare {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.compare.stacked {
  grid-template-columns: 1fr;
}
.compare-col {
  background: #f8fbfc;
  border: 1px solid #e4edf0;
  border-radius: 12px;
  padding: 8px;
  min-height: 280px;
}
.compare-col .label {
  font-size: 12px;
  color: #64748b;
  margin-bottom: 8px;
}
.compare-col img {
  width: 100%;
  height: auto;
  display: block;
  border-radius: 8px;
  image-rendering: auto;
}
.preview-info,
.preview-note,
.hint,
.hint-text {
  font-size: 12px;
  color: #718096;
}
.preview-info {
  margin-top: 10px;
}
.preview-note {
  margin-top: 8px;
  color: #8a6d3b;
}
.hint {
  display: grid;
  place-items: center;
  min-height: 220px;
  text-align: center;
}
.settings {
  flex: 1;
  overflow: auto;
  padding: 12px;
}
.section-label {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #94a3b8;
  margin: 4px 0 10px;
}
.task-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-bottom: 16px;
}
.task-card {
  text-align: left;
  border: 1px solid #dbe7eb;
  border-radius: 14px;
  padding: 12px;
  background: #f8fbfc;
  cursor: pointer;
}
.task-card.active {
  border-color: #0f766e;
  background: linear-gradient(180deg, #ecfdf5, #eff6ff);
}
.task-title {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: #183b56;
}
.task-desc {
  display: block;
  margin-top: 4px;
  font-size: 11px;
  color: #718096;
}
.field {
  margin-bottom: 14px;
}
.field > .label {
  font-size: 12px;
  color: #607080;
  margin-bottom: 6px;
}
.two-col {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.warn {
  margin-top: 8px;
  font-size: 12px;
  color: #b45309;
  line-height: 1.45;
}
.warn code {
  background: #fff7ed;
  padding: 1px 4px;
  border-radius: 4px;
}
.logs {
  max-height: 220px;
  overflow: auto;
  font-family: Consolas, "Courier New", monospace;
  font-size: 11px;
  line-height: 1.5;
  color: #334155;
  background: #f8fafc;
  border-radius: 10px;
  padding: 8px;
}
.empty-wrap {
  padding: 24px 12px;
}
.empty-wrap.tall {
  min-height: 320px;
  display: grid;
  place-items: center;
}
.settings-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.35);
  z-index: 90;
}

@media (max-width: 1280px) {
  .grid {
    grid-template-columns: 240px minmax(0, 1fr) 300px;
  }
}

@media (max-width: 1080px) {
  .grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .grid.list-open {
    grid-template-columns: 240px minmax(0, 1fr);
  }
  .list-panel {
    display: none;
  }
  .grid.list-open .list-panel {
    display: flex;
  }
  .settings-panel {
    position: fixed;
    top: 0;
    right: 0;
    bottom: 0;
    width: min(360px, 92vw);
    z-index: 100;
    transform: translateX(110%);
    transition: transform 0.22s ease;
    border-radius: 16px 0 0 16px;
  }
  .settings-panel.open {
    transform: translateX(0);
  }
}

@media (max-width: 720px) {
  .header {
    padding: 10px 12px;
  }
  .grid,
  .grid.list-open {
    grid-template-columns: minmax(0, 1fr);
    padding: 8px;
    gap: 8px;
  }
  .list-panel {
    max-height: 220px;
  }
  .compare-col {
    min-height: 180px;
  }
}
</style>
