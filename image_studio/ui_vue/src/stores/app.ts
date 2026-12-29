import { defineStore } from "pinia";
import { computed, ref } from "vue";
import {
  cancelJob,
  dialogFiles,
  dialogFolder,
  getJob,
  inspectFiles,
  listFilters,
  listModels,
  previewEffects,
  previewUpscale,
  previewUrl as buildPreviewUrl,
  scanDir,
  startProcess,
  subscribeJobStream,
} from "@/api/client";
import type {
  EffectParams,
  FaceRestorerInfo,
  FilterPreset,
  ImageInfo,
  JobStatus,
  ModelInfo,
  TaskType,
} from "@/types";

export const useAppStore = defineStore("app", () => {
  const taskType = ref<TaskType>("batch");
  const images = ref<ImageInfo[]>([]);
  const selectedPath = ref<string | null>(null);
  const inputDir = ref("");
  const outputDir = ref("");
  const recursive = ref(false);

  const models = ref<ModelInfo[]>([]);
  const filters = ref<FilterPreset[]>([]);
  const modelId = ref("realesrgan-x4plus");
  const scale = ref(4);
  const outputFormat = ref("keep");
  const quality = ref(90);
  const tileSize = ref(0);
  const overlap = ref(24);
  const tileWorkers = ref(0);

  const faceRestore = ref(false);
  const faceRestorer = ref("codeformer");
  const faceStrength = ref(0.25);
  const faceFidelity = ref(0.9);
  const faceEyeProtect = ref(0.98);
  const realismEnable = ref(false);
  const realismStrength = ref(0.22);
  const realismTexture = ref(0.18);
  const realismGrain = ref(0.1);
  const faceRestoreReady = ref(false);
  const faceRestorers = ref<FaceRestorerInfo[]>([]);

  const resizeMode = ref("none");
  const width = ref(0);
  const height = ref(0);
  const resizeScale = ref(1);
  const maxSide = ref(0);
  const cropMode = ref("none");
  const cropRatio = ref("");
  const keepExif = ref(false);
  const brightness = ref(100);
  const contrast = ref(100);
  const saturation = ref(100);
  const sharpen = ref(0);
  const filterId = ref("none");
  const filterStrength = ref(100);
  const autoContrast = ref(false);

  const overwrite = ref(false);
  const nameSuffix = ref("_out");

  const previewUrl = ref("");
  const previewInfo = ref<ImageInfo | null>(null);
  const compareOriginal = ref("");
  const compareResult = ref("");
  const compareNote = ref("");
  const loadingCompare = ref(false);
  const busy = ref(false);
  const scanning = ref(false);
  const modelsLoadFailed = ref(false);
  const job = ref<JobStatus | null>(null);
  let unsubStream: (() => void) | null = null;
  let pollTimer: number | null = null;

  const selected = computed(() => images.value.find((i) => i.path === selectedPath.value) || null);
  const selectedIndex = computed(() =>
    selectedPath.value ? images.value.findIndex((i) => i.path === selectedPath.value) : -1,
  );
  const selectedJobItem = computed(() =>
    selectedPath.value && job.value?.items ? job.value.items[selectedPath.value] : null,
  );
  const modelReady = computed(() => models.value.find((m) => m.id === modelId.value)?.ready ?? false);
  const canPrev = computed(() => selectedIndex.value > 0);
  const canNext = computed(
    () => selectedIndex.value >= 0 && selectedIndex.value < images.value.length - 1,
  );
  const isUpscaleTask = computed(() => taskType.value === "upscale");
  const canPreview = computed(() => !!selectedPath.value && (!isUpscaleTask.value || modelReady.value));
  const progressPct = computed(() => {
    const j = job.value;
    if (!j || !j.total) return 0;
    if (typeof j.percent === "number") return Math.max(0, Math.min(100, Math.round(j.percent)));
    return Math.round(((j.success + j.failed_count) / j.total) * 100);
  });

  const effects = computed<EffectParams>(() => ({
    brightness: brightness.value,
    contrast: contrast.value,
    saturation: saturation.value,
    sharpen: sharpen.value,
    filter_id: filterId.value,
    filter_strength: filterStrength.value,
    auto_contrast: autoContrast.value,
  }));

  const selectedModel = computed(() => models.value.find((m) => m.id === modelId.value) || null);
  const effectiveScale = computed(() => {
    const cap = selectedModel.value?.scale || scale.value;
    return Math.min(scale.value, cap);
  });
  const selectedIsLarge = computed(() => {
    const img = selected.value;
    return !!img && Math.max(img.width, img.height) >= 1600;
  });
  const selectedLooksClearPortrait = computed(() => {
    const img = selected.value;
    if (!img) return false;
    const longSide = Math.max(img.width, img.height);
    const shortSide = Math.min(img.width, img.height);
    return longSide >= 1000 && shortSide >= 720 && longSide / shortSide <= 1.85;
  });
  const qualityHints = computed(() => {
    const hints: string[] = [];
    if (taskType.value !== "upscale") return hints;
    if (selectedIsLarge.value && scale.value >= 4) {
      hints.push("当前图已经较大，4× 容易过锐，建议改用 2× 或「照片 x2」模型。");
    }
    if (selectedLooksClearPortrait.value && faceRestore.value) {
      hints.push("这张看起来是清晰人像，开启人脸修复容易画坏眼妆，建议关闭。");
    }
    if (selectedModel.value && scale.value > selectedModel.value.scale) {
      hints.push(`当前模型最高 ${selectedModel.value.scale}×，输出会自动限制为 ${selectedModel.value.scale}×。`);
    }
    return hints;
  });

  const estimatedOut = computed(() => {
    const img = selected.value;
    if (!img) return "";
    if (taskType.value === "upscale") {
      return `${img.width * effectiveScale.value} × ${img.height * effectiveScale.value}`;
    }
    if (resizeMode.value === "scale") {
      return `${Math.round(img.width * resizeScale.value)} × ${Math.round(img.height * resizeScale.value)}`;
    }
    if (resizeMode.value === "max" && maxSide.value > 0) {
      const s = Math.min(1, maxSide.value / Math.max(img.width, img.height));
      return `${Math.round(img.width * s)} × ${Math.round(img.height * s)}`;
    }
    if (["exact", "fit", "fill"].includes(resizeMode.value) && (width.value > 0 || height.value > 0)) {
      const w = width.value || Math.round(img.width * (height.value / img.height));
      const h = height.value || Math.round(img.height * (width.value / img.width));
      return `${w} × ${h}`;
    }
    return `${img.width} × ${img.height}`;
  });

  function formatSize(n: number) {
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
    return `${(n / 1024 / 1024).toFixed(2)} MB`;
  }

  function defaultOutputDir(parent: string) {
    return parent + (taskType.value === "upscale" ? "\\ai_enhanced" : "\\processed");
  }

  function buildPayload(files: string[]) {
    return {
      files,
      output_dir: outputDir.value.trim(),
      task_type: taskType.value,
      model_id: modelId.value,
      scale: effectiveScale.value,
      output_format: outputFormat.value,
      quality: quality.value,
      tile_size: tileSize.value,
      overlap: overlap.value,
      tile_workers: Math.max(0, Math.min(4, Math.trunc(Number(tileWorkers.value || 0)))),
      face_restore: faceRestore.value,
      face_restorer: faceRestorer.value,
      face_strength: faceStrength.value,
      face_fidelity: faceFidelity.value,
      face_eye_protect: faceEyeProtect.value,
      realism_enable: realismEnable.value,
      realism_strength: realismStrength.value,
      realism_texture: realismTexture.value,
      realism_grain: realismGrain.value,
      resize_mode: resizeMode.value,
      width: width.value,
      height: height.value,
      resize_scale: resizeScale.value,
      max_side: maxSide.value,
      crop_mode: cropMode.value,
      crop: null,
      crop_ratio: cropRatio.value,
      per_image_crops: {},
      keep_exif: keepExif.value,
      effects: effects.value,
      overwrite: overwrite.value,
      name_suffix: nameSuffix.value || (taskType.value === "upscale" ? `_x${effectiveScale.value}` : "_out"),
    };
  }

  async function loadModels() {
    modelsLoadFailed.value = false;
    try {
      const data = await listModels();
      models.value = data.models;
      faceRestoreReady.value = data.face_restore?.ready ?? false;
      faceRestorers.value = data.face_restore?.restorers || [];
      if (data.face_restore?.default_restorer) {
        const preferred = data.face_restore.default_restorer;
        const preferredReady = faceRestorers.value.find((r) => r.id === preferred)?.ready;
        if (preferredReady) faceRestorer.value = preferred;
        else {
          const firstReady = faceRestorers.value.find((r) => r.ready);
          if (firstReady) faceRestorer.value = firstReady.id;
        }
      }
      if (!models.value.some((m) => m.id === modelId.value) && data.default) {
        modelId.value = data.default;
      }
    } catch {
      models.value = [];
      modelsLoadFailed.value = true;
    }
  }

  async function loadFilters() {
    try {
      const data = await listFilters();
      filters.value = data.filters;
    } catch {
      filters.value = [{ id: "none", name: "原图", desc: "不应用滤镜" }];
    }
  }

  async function refreshCompare() {
    if (!selectedPath.value) {
      compareOriginal.value = "";
      compareResult.value = "";
      return;
    }
    if (taskType.value === "upscale" && !modelReady.value) {
      compareOriginal.value = previewUrl.value;
      compareResult.value = "";
      compareNote.value = "AI 模型未就绪，请先下载模型";
      return;
    }
    loadingCompare.value = true;
    compareNote.value = "";
    const reqPath = selectedPath.value;
    try {
      if (taskType.value === "batch") {
        const data = await previewEffects({
          path: reqPath,
          max_side: 900,
          apply_crop: true,
          crop_mode: cropMode.value,
          crop: null,
          crop_ratio: cropRatio.value,
          effects: effects.value,
        });
        if (selectedPath.value !== reqPath) return;
        compareOriginal.value = data.original;
        compareResult.value = data.effected;
        compareNote.value = data.has_effects ? "基础处理预览已生成" : "";
      } else {
        const data = await previewUpscale({
          path: reqPath,
          model_id: modelId.value,
          scale: effectiveScale.value,
          max_side: 240,
          face_restore: faceRestore.value && faceRestoreReady.value,
          face_restorer: faceRestorer.value,
          face_strength: faceStrength.value,
          face_fidelity: faceFidelity.value,
          face_eye_protect: faceEyeProtect.value,
          realism_enable: realismEnable.value,
          realism_strength: realismStrength.value,
          realism_texture: realismTexture.value,
          realism_grain: realismGrain.value,
        });
        if (selectedPath.value !== reqPath) return;
        compareOriginal.value = data.original;
        compareResult.value = data.upscaled;
        compareNote.value = data.note || "";
      }
    } catch {
      if (selectedPath.value !== reqPath) return;
      compareOriginal.value = previewUrl.value;
      compareResult.value = "";
      compareNote.value = "";
    } finally {
      if (selectedPath.value === reqPath) loadingCompare.value = false;
    }
  }

  async function pickInputFolder() {
    const path = await dialogFolder();
    if (!path) return;
    inputDir.value = path;
    if (!outputDir.value) outputDir.value = defaultOutputDir(path);
    await loadFromDir();
  }

  async function pickOutputFolder() {
    const path = await dialogFolder();
    if (path) outputDir.value = path;
  }

  async function pickFiles() {
    const files = await dialogFiles();
    if (!files.length) return;
    scanning.value = true;
    try {
      const data = await inspectFiles(files);
      images.value = data.images;
      if (images.value.length) {
        applyAdaptiveDefaults(images.value);
        selectImage(images.value[0].path);
        const parent = images.value[0].path.replace(/[^\\/]+$/, "").replace(/[\\/]$/, "");
        if (!outputDir.value && parent) outputDir.value = defaultOutputDir(parent);
      }
    } finally {
      scanning.value = false;
    }
  }

  async function loadFromDir() {
    if (!inputDir.value.trim()) return;
    scanning.value = true;
    try {
      const data = await scanDir(inputDir.value.trim(), recursive.value);
      images.value = data.images;
      if (images.value.length) {
        applyAdaptiveDefaults(images.value);
        selectImage(images.value[0].path);
      }
      else {
        selectedPath.value = null;
        previewUrl.value = "";
      }
    } finally {
      scanning.value = false;
    }
  }

  function selectImage(path: string) {
    selectedPath.value = path;
    compareOriginal.value = "";
    compareResult.value = "";
    compareNote.value = "";
    previewInfo.value = images.value.find((i) => i.path === path) || null;
    previewUrl.value = buildPreviewUrl(path, 900);
  }

  function selectPrev() {
    if (!canPrev.value) return;
    selectImage(images.value[selectedIndex.value - 1].path);
  }

  function selectNext() {
    if (!canNext.value) return;
    selectImage(images.value[selectedIndex.value + 1].path);
  }

  function clearImages() {
    images.value = [];
    selectedPath.value = null;
    previewUrl.value = "";
    compareOriginal.value = "";
    compareResult.value = "";
    compareNote.value = "";
  }

  function applyJobSnapshot(snap: JobStatus) {
    job.value = snap;
    if (snap.running) {
      if (pollTimer == null) startPolling();
    } else if (pollTimer != null && snap.result != null) {
      stopPolling();
      if (taskType.value === "upscale") void loadModels();
    }
  }

  function startPolling() {
    stopPolling();
    pollTimer = window.setInterval(async () => {
      try {
        applyJobSnapshot(await getJob());
      } catch {
        /* ignore */
      }
    }, 250);
  }

  function stopPolling() {
    if (pollTimer != null) {
      window.clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  function startRealtime() {
    stopRealtime();
    unsubStream = subscribeJobStream(applyJobSnapshot, () => {
      startPolling();
    });
    getJob()
      .then(applyJobSnapshot)
      .catch(() => undefined);
  }

  function stopRealtime() {
    unsubStream?.();
    unsubStream = null;
    stopPolling();
  }

  async function runProcess() {
    if (!images.value.length) return;
    if (!outputDir.value.trim()) return;
    busy.value = true;
    try {
      await startProcess(buildPayload(images.value.map((i) => i.path)));
      startPolling();
      const snap = await getJob();
      applyJobSnapshot(snap);
    } finally {
      busy.value = false;
    }
  }

  async function stopProcess() {
    if (job.value?.running) {
      job.value = {
        ...job.value,
        phase: "cancelling",
        detail: "正在取消，等待当前文件处理结束…",
      };
    }
    startPolling();
    try {
      await cancelJob();
      applyJobSnapshot(await getJob());
    } catch {
      /* keep optimistic state; polling will catch up */
    }
  }

  function onTaskTypeChange(value: TaskType) {
    taskType.value = value;
    compareOriginal.value = "";
    compareResult.value = "";
    compareNote.value = "";
    outputFormat.value = value === "upscale" ? "png" : "keep";
    quality.value = value === "upscale" ? 95 : 90;
    nameSuffix.value = value === "upscale" ? `_x${scale.value}` : "_out";
    if (outputDir.value && images.value.length) {
      const parent = images.value[0].path.replace(/[^\\/]+$/, "").replace(/[\\/]$/, "");
      outputDir.value = defaultOutputDir(parent);
    }
  }

  function applyAdaptiveDefaults(list: ImageInfo[]) {
    if (!list.length) return;
    const maxLong = Math.max(...list.map((img) => Math.max(img.width, img.height)));
    if (maxLong < 1600) return;
    scale.value = 2;
    if (models.value.some((m) => m.id === "realesrgan-x2plus")) {
      modelId.value = "realesrgan-x2plus";
    }
    if (taskType.value === "upscale") nameSuffix.value = "_x2";
  }

  function onScaleChange(v: number) {
    const cap = selectedModel.value?.scale || v;
    scale.value = Math.min(v, cap);
    if (taskType.value === "upscale") nameSuffix.value = `_x${scale.value}`;
  }

  function onModelChange(id: string) {
    modelId.value = id;
    const spec = models.value.find((m) => m.id === id);
    if (spec && scale.value > spec.scale) {
      scale.value = spec.scale;
      if (taskType.value === "upscale") nameSuffix.value = `_x${scale.value}`;
    }
  }

  const selectedFaceRestorer = computed(
    () => faceRestorers.value.find((r) => r.id === faceRestorer.value) || null,
  );

  return {
    taskType,
    images,
    selectedPath,
    inputDir,
    outputDir,
    recursive,
    models,
    filters,
    modelId,
    scale,
    outputFormat,
    quality,
    tileSize,
    overlap,
    tileWorkers,
    faceRestore,
    faceRestorer,
    faceStrength,
    faceFidelity,
    faceEyeProtect,
    realismEnable,
    realismStrength,
    realismTexture,
    realismGrain,
    faceRestoreReady,
    faceRestorers,
    selectedFaceRestorer,
    resizeMode,
    width,
    height,
    resizeScale,
    maxSide,
    cropMode,
    cropRatio,
    keepExif,
    brightness,
    contrast,
    saturation,
    sharpen,
    filterId,
    filterStrength,
    autoContrast,
    overwrite,
    nameSuffix,
    previewUrl,
    previewInfo,
    compareOriginal,
    compareResult,
    compareNote,
    loadingCompare,
    busy,
    scanning,
    modelsLoadFailed,
    job,
    selected,
    selectedIndex,
    selectedJobItem,
    modelReady,
    canPreview,
    canPrev,
    canNext,
    isUpscaleTask,
    selectedModel,
    effectiveScale,
    selectedIsLarge,
    selectedLooksClearPortrait,
    qualityHints,
    estimatedOut,
    progressPct,
    formatSize,
    loadModels,
    loadFilters,
    pickInputFolder,
    pickOutputFolder,
    pickFiles,
    loadFromDir,
    selectImage,
    selectPrev,
    selectNext,
    clearImages,
    startRealtime,
    runProcess,
    stopProcess,
    onTaskTypeChange,
    onScaleChange,
    onModelChange,
    onFaceRestoreChange: (enabled: boolean) => (faceRestore.value = enabled),
    onFaceRestorerChange: (id: string) => (faceRestorer.value = id),
    onFaceStrengthChange: (value: number) => (faceStrength.value = value),
    onFaceFidelityChange: (value: number) => (faceFidelity.value = value),
    onFaceEyeProtectChange: (value: number) => (faceEyeProtect.value = value),
    onRealismEnableChange: (enabled: boolean) => (realismEnable.value = enabled),
    onRealismStrengthChange: (value: number) => (realismStrength.value = value),
    onRealismTextureChange: (value: number) => (realismTexture.value = value),
    onRealismGrainChange: (value: number) => (realismGrain.value = value),
    refreshCompare,
  };
});
