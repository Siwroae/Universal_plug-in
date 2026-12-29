export interface ImageInfo {
  path: string;
  name: string;
  width: number;
  height: number;
  format: string;
  size_bytes: number;
}

export type TaskType = "batch" | "upscale";
export type FileJobStatus = "pending" | "running" | "done" | "error" | "skipped";

export interface FileJobItem {
  path: string;
  name: string;
  status: FileJobStatus;
  error: string | null;
  output: string | null;
}

export interface JobStatus {
  running: boolean;
  current: number;
  total: number;
  success: number;
  failed_count: number;
  current_file: string;
  current_name: string;
  phase: string;
  detail?: string;
  tile_current?: number;
  tile_total?: number;
  percent?: number;
  last_error: string | null;
  result: {
    total?: number;
    success?: number;
    failed?: { path: string; error: string }[];
    cancelled?: boolean;
    error?: string;
  } | null;
  logs: string[];
  seq: number;
  items: Record<string, FileJobItem>;
}

export interface ModelInfo {
  id: string;
  name: string;
  desc: string;
  scale: number;
  tile: number;
  filename: string;
  ready: boolean;
  path: string;
  size_bytes: number;
}

export interface FaceRestorerInfo {
  id: string;
  name: string;
  desc: string;
  filename: string;
  supports_fidelity: boolean;
  ready: boolean;
  path: string;
  size_bytes: number;
}

export interface FaceRestoreStatus {
  ready: boolean;
  default_restorer?: string;
  restorers?: FaceRestorerInfo[];
  files: Record<
    string,
    {
      filename: string;
      path: string;
      ready: boolean;
      size_bytes: number;
    }
  >;
}

export interface FilterPreset {
  id: string;
  name: string;
  desc: string;
}

export interface EffectParams {
  brightness: number;
  contrast: number;
  saturation: number;
  sharpen: number;
  filter_id: string;
  filter_strength: number;
  auto_contrast: boolean;
}

export interface ProcessPayload {
  files: string[];
  output_dir: string;
  task_type: TaskType;
  model_id: string;
  scale: number;
  output_format: string;
  quality: number;
  tile_size: number;
  overlap: number;
  tile_workers: number;
  face_restore: boolean;
  face_restorer: string;
  face_strength: number;
  face_fidelity: number;
  face_eye_protect: number;
  realism_enable: boolean;
  realism_strength: number;
  realism_texture: number;
  realism_grain: number;
  resize_mode: string;
  width: number;
  height: number;
  resize_scale: number;
  max_side: number;
  crop_mode: string;
  crop: { x: number; y: number; w: number; h: number } | null;
  crop_ratio: string;
  per_image_crops: Record<string, { x: number; y: number; w: number; h: number }>;
  keep_exif: boolean;
  effects: EffectParams;
  overwrite: boolean;
  name_suffix: string;
}
