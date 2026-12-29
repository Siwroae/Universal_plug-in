import axios from "axios";

const TOKEN_KEY = "ddns_token";

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function setToken(token: string) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

const api = axios.create({ baseURL: "/api" });

api.interceptors.request.use((config) => {
  const token = getToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (r) => r,
  (error) => {
    if (error.response?.status === 401 && getToken()) {
      setToken("");
      window.location.reload();
    }
    return Promise.reject(error);
  }
);

export interface TaskItem {
  id: string;
  name: string;
  provider: string;
  config: Record<string, string>;
  interval: number;
  enabled: boolean;
  last_ip: string;
  last_update: string;
  last_status: string;
}

export interface ProviderInfo {
  name: string;
  display_name: string;
  description: string;
  setup_guide: string;
  fields: FieldDef[];
}

export interface FieldDef {
  key: string;
  label: string;
  type?: string;
  required?: boolean;
  placeholder?: string;
  secret?: boolean;
  hint?: string;
  options?: string[];
  advanced?: boolean;
  example?: string;
}

export interface AppStatus {
  public_ip: string | null;
  ip_error: string | null;
  service_running: boolean;
  task_count: number;
}

export const login = (username: string, password: string) =>
  api.post<{ success: boolean; token: string; message: string }>("/login", { username, password }).then((r) => r.data);

export const fetchStatus = () => api.get<AppStatus>("/status").then((r) => r.data);
export const refreshIp = () => api.post("/ip/refresh").then((r) => r.data);
export const fetchProviders = () => api.get<ProviderInfo[]>("/providers").then((r) => r.data);
export const fetchTasks = () => api.get<TaskItem[]>("/tasks").then((r) => r.data);
export const createTask = (data: Partial<TaskItem>) => api.post<TaskItem>("/tasks", data).then((r) => r.data);
export const updateTask = (id: string, data: Partial<TaskItem>) => api.put<TaskItem>(`/tasks/${id}`, data).then((r) => r.data);
export const deleteTask = (id: string) => api.delete(`/tasks/${id}`).then((r) => r.data);
export const runTask = (id: string) => api.post(`/tasks/${id}/run`).then((r) => r.data);
export const startService = () => api.post("/service/start").then((r) => r.data);
export const stopService = () => api.post("/service/stop").then((r) => r.data);
export const fetchSettings = () => api.get("/settings").then((r) => r.data);
export const updateSettings = (data: Record<string, any>) => api.put("/settings", data).then((r) => r.data);
export const changePassword = (oldPassword: string, newPassword: string) =>
  api.post("/change-password", { old_password: oldPassword, new_password: newPassword }).then((r) => r.data);
