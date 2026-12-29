import axios from "axios";
import type {
  EffectParams,
  FaceRestoreStatus,
  FilterPreset,
  ImageInfo,
  JobStatus,
  ModelInfo,
  ProcessPayload,
} from "@/types";

const http = axios.create({ timeout: 300000 });

export async function dialogFolder(): Promise<string | null> {
  const { data } = await http.post<{ path: string | null }>("/api/dialog/folder");
  return data.path;
}

export async function dialogFiles(): Promise<string[]> {
  const { data } = await http.post<{ files: string[] }>("/api/dialog/files");
  return data.files || [];
}

export async function scanDir(directory: string, recursive = false) {
  const { data } = await http.post<{ directory: string; count: number; images: ImageInfo[] }>(
    "/api/scan",
    { directory, recursive },
  );
  return data;
}

export async function inspectFiles(files: string[]) {
  const { data } = await http.post<{ count: number; images: ImageInfo[] }>("/api/inspect", files);
  return data;
}

export function previewUrl(path: string, maxSide = 900) {
  return `/api/preview?path=${encodeURIComponent(path)}&max_side=${maxSide}&t=${Date.now()}`;
}

export async function listModels() {
  const { data } = await http.get<{
    models: ModelInfo[];
    default: string;
    face_restore: FaceRestoreStatus;
  }>("/api/models");
  return data;
}

export async function listFilters() {
  const { data } = await http.get<{ filters: FilterPreset[] }>("/api/effects/filters");
  return data;
}

export async function previewEffects(payload: {
  path: string;
  max_side?: number;
  apply_crop: boolean;
  crop_mode: string;
  crop: { x: number; y: number; w: number; h: number } | null;
  crop_ratio: string;
  effects: EffectParams;
}) {
  const { data } = await http.post<{
    original: string;
    effected: string;
    has_effects: boolean;
  }>("/api/effects/preview", payload);
  return data;
}

export async function previewUpscale(payload: {
  path: string;
  model_id: string;
  scale: number;
  max_side?: number;
  face_restore: boolean;
  face_restorer: string;
  face_strength: number;
  face_fidelity: number;
  face_eye_protect: number;
  realism_enable: boolean;
  realism_strength: number;
  realism_texture: number;
  realism_grain: number;
}) {
  const { data } = await http.post<{
    original: string;
    upscaled: string;
    scale: number;
    face_restore: boolean;
    face_restorer: string;
    realism_enable?: boolean;
    faces_restored?: number;
    face_mode?: string;
    note?: string;
  }>("/api/upscale/preview", payload);
  return data;
}

export async function startProcess(payload: ProcessPayload) {
  const { data } = await http.post("/api/process", payload);
  return data;
}

export async function getJob(): Promise<JobStatus> {
  const { data } = await http.get<JobStatus>("/api/job");
  return data;
}

export async function cancelJob() {
  const { data } = await http.post("/api/job/cancel");
  return data;
}

export function subscribeJobStream(
  onProgress: (job: JobStatus) => void,
  onError?: (err: Event) => void,
): () => void {
  const es = new EventSource("/api/job/stream");
  es.addEventListener("progress", (ev) => {
    try {
      const data = JSON.parse((ev as MessageEvent).data) as JobStatus;
      onProgress(data);
    } catch {
      /* ignore */
    }
  });
  es.onerror = (err) => {
    onError?.(err);
  };
  return () => {
    es.close();
  };
}
