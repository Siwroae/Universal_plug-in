import { defineStore } from "pinia";
import { ref, computed } from "vue";
import * as api from "@/api/client";
import { setToken as setStoredToken } from "@/api/client";
import type { TaskItem, ProviderInfo, AppStatus } from "@/api/client";

export const useAppStore = defineStore("app", () => {
  const status = ref<AppStatus>({ public_ip: null, ip_error: null, service_running: false, task_count: 0 });
  const tasks = ref<TaskItem[]>([]);
  const providers = ref<ProviderInfo[]>([]);
  const settings = ref<Record<string, any>>({});
  const logs = ref<string[]>([]);
  const loading = ref(false);

  const isLoggedIn = ref(false);
  const checkingAuth = ref(true);

  const publicIp = computed(() => status.value.public_ip);
  const serviceRunning = computed(() => status.value.service_running);
  const authEnabled = computed(() => settings.value.web_auth === true);

  function _setStatus(s: AppStatus) {
    status.value = { ...s };
  }

  function _setSettings(s: Record<string, any>) {
    settings.value = { ...s };
  }

  async function checkAuth() {
    checkingAuth.value = true;
    try {
      await api.fetchStatus();
      isLoggedIn.value = true;
    } catch (e: any) {
      if (e.response?.status === 401) {
        isLoggedIn.value = false;
        setStoredToken("");
      } else {
        isLoggedIn.value = true;
      }
    } finally {
      checkingAuth.value = false;
    }
  }

  async function doLogin(username: string, password: string) {
    const result = await api.login(username, password);
    if (result.success && result.token) {
      setStoredToken(result.token);
      isLoggedIn.value = true;
      await loadAll();
    }
    return result;
  }

  function doLogout() {
    setStoredToken("");
    isLoggedIn.value = false;
    tasks.value = [];
    providers.value = [];
    logs.value = [];
    settings.value = {};
    status.value = { public_ip: null, ip_error: null, service_running: false, task_count: 0 };
  }

  async function loadAll() {
    loading.value = true;
    try {
      const [s, t, p, st] = await Promise.all([
        api.fetchStatus(),
        api.fetchTasks(),
        api.fetchProviders(),
        api.fetchSettings(),
      ]);
      _setStatus(s as AppStatus);
      tasks.value = [...t];
      providers.value = [...p];
      _setSettings(st);
    } catch {
      // ignore
    } finally {
      loading.value = false;
    }
  }

  async function refreshTasks() {
    try {
      tasks.value = [...(await api.fetchTasks())];
    } catch {}
  }

  async function refreshStatus() {
    try {
      _setStatus((await api.fetchStatus()) as AppStatus);
    } catch {}
  }

  async function doRefreshIp() {
    const result = await api.refreshIp();
    await refreshStatus();
    return result;
  }

  async function doCreateTask(data: Partial<TaskItem>) {
    const created = await api.createTask(data);
    await refreshTasks();
    await refreshStatus();
    return created;
  }

  async function doUpdateTask(id: string, data: Partial<TaskItem>) {
    await api.updateTask(id, data);
    await refreshTasks();
    await refreshStatus();
  }

  async function doDeleteTask(id: string) {
    await api.deleteTask(id);
    await refreshTasks();
    await refreshStatus();
  }

  async function doRunTask(id: string) {
    await api.runTask(id);
    // 后台线程异步执行，短暂等待后刷新状态
    await new Promise((r) => setTimeout(r, 800));
    await refreshTasks();
    await refreshStatus();
  }

  async function doStartService() {
    await api.startService();
    await loadAll();
  }

  async function doStopService() {
    await api.stopService();
    await loadAll();
  }

  async function doSaveSettings(data: Record<string, any>) {
    _setSettings(await api.updateSettings(data));
  }

  function addLog(msg: string) {
    logs.value = [...logs.value, msg].slice(-200);
  }

  function clearLogs() {
    logs.value = [];
  }

  return {
    status, tasks, providers, settings, logs, loading,
    isLoggedIn, checkingAuth, authEnabled,
    publicIp, serviceRunning,
    checkAuth, doLogin, doLogout,
    loadAll, refreshTasks, refreshStatus, doRefreshIp, doCreateTask, doUpdateTask, doDeleteTask,
    doRunTask, doStartService, doStopService, doSaveSettings, addLog, clearLogs,
  };
});
