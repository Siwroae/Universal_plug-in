"""Background DDNS update service."""

import gc
import threading
import time
from datetime import datetime

from collections.abc import Callable

from src.core.config import LogCallback
from src.core.models import TaskDict
from src.providers import get_provider

IpCallback = Callable[[str], None]
PersistCallback = Callable[[], None]


class DDNSService:
    def __init__(
        self,
        log_callback: LogCallback | None = None,
        ip_callback: IpCallback | None = None,
        persist_callback: PersistCallback | None = None,
    ):
        self._log_callback = log_callback
        self._ip_callback = ip_callback
        self._persist_callback = persist_callback
        self._tasks: list[TaskDict] = []
        self._all_tasks: list[TaskDict] = []  # 保存所有任务（包括停用的）
        self._running = False
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._last_ips: dict[str, str] = {}
        self._executing: set[str] = set()
        self._wake_event = threading.Event()
        self._dirty = False

    @property
    def running(self) -> bool:
        return self._running

    def set_tasks(self, tasks: list[TaskDict]) -> None:
        with self._lock:
            self._all_tasks = list(tasks)  # 保存所有任务
            self._tasks = [t for t in tasks if t.get("enabled", True)]  # 只保留启用的任务用于自动执行
        self._wake_event.set()

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._wake_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._log("DDNS 服务已启动")

    def stop(self) -> None:
        self._running = False
        self._wake_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
        self._thread = None
        self._flush_persist()
        self._log("DDNS 服务已停止")

    def update_now(self, task_id: str | None = None) -> None:
        threading.Thread(target=self._update_tasks, args=(task_id,), daemon=True).start()

    def _log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{timestamp}] {message}"
        if self._log_callback:
            self._log_callback(line)

    def _mark_dirty(self) -> None:
        self._dirty = True

    def _flush_persist(self) -> None:
        if not self._dirty:
            return
        self._dirty = False
        if self._persist_callback:
            try:
                self._persist_callback()
            except Exception as exc:
                self._log(f"保存任务状态失败: {exc}")

    def _calc_next_due(self, next_run: dict[str, float]) -> float:
        now = time.time()
        earliest = None
        for due in next_run.values():
            if earliest is None or due < earliest:
                earliest = due
        if earliest is None:
            return 3600.0
        return max(earliest - now, 0)

    def _cleanup_stale_entries(self, next_run: dict[str, float], active_ids: set[str]) -> None:
        for task_id in list(next_run):
            if task_id not in active_ids:
                del next_run[task_id]
        with self._lock:
            for task_id in list(self._last_ips):
                if task_id not in active_ids and not any(t["id"] == task_id for t in self._all_tasks):
                    del self._last_ips[task_id]

    def _run_loop(self) -> None:
        next_run: dict[str, float] = {}
        iteration = 0
        while self._running:
            iteration += 1
            if iteration % 10 == 0:
                gc.collect()
            now = time.time()
            with self._lock:
                tasks = list(self._tasks)

            active_ids: set[str] = set()
            for task in tasks:
                task_id = task["id"]
                active_ids.add(task_id)
                interval = max(60, int(task.get("interval", 300) or 300))
                due = next_run.get(task_id, 0)
                if now >= due:
                    self._execute_task(task)
                    next_run[task_id] = now + interval

            self._cleanup_stale_entries(next_run, active_ids)
            self._flush_persist()

            sleep_sec = self._calc_next_due(next_run)
            self._wake_event.wait(timeout=sleep_sec)
            self._wake_event.clear()

    def _update_tasks(self, task_id: str | None = None) -> None:
        with self._lock:
            # 从所有任务中查找（包括停用的），允许手动执行停用的任务
            tasks = [t for t in self._all_tasks if task_id is None or t["id"] == task_id]
        for task in tasks:
            self._execute_task(task)
        self._flush_persist()

    def _execute_task(self, task: TaskDict) -> None:
        task_id = task["id"]
        with self._lock:
            if task_id in self._executing:
                self._log(f"[{task.get('name') or task.get('provider')}] 任务正在执行中，跳过重复触发")
                return
            self._executing.add(task_id)

        try:
            self._do_execute_task(task)
        finally:
            with self._lock:
                self._executing.discard(task_id)

    def _do_execute_task(self, task: TaskDict) -> None:
        provider_name = task.get("provider", "")
        provider = get_provider(provider_name)
        task_name = task.get("name") or provider_name
        config = task.get("config", {})

        if not provider:
            self._log(f"[{task_name}] 未知服务商: {provider_name}")
            return

        valid, err = provider.validate_config(config)
        if not valid:
            self._log(f"[{task_name}] 配置无效: {err}")
            task["last_status"] = f"配置无效: {err}"
            self._mark_dirty()
            return

        try:
            ip = provider.get_public_ip(config)
            self._log(f"[{task_name}] 检测到公网 IP: {ip}")
            if self._ip_callback:
                self._ip_callback(ip)
        except Exception as exc:
            self._log(f"[{task_name}] 获取公网 IP 失败: {exc}")
            task["last_status"] = f"获取 IP 失败: {exc}"
            self._mark_dirty()
            return

        cached = self._last_ips.get(task["id"])
        if cached == ip and task.get("last_ip") == ip:
            self._log(f"[{task_name}] IP 未变化 ({ip})，跳过更新")
            task["last_status"] = "IP 未变化"
            self._mark_dirty()
            return

        result = provider.update(config, ip)
        task["last_ip"] = ip if result.success else task.get("last_ip", "")
        task["last_update"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        task["last_status"] = result.message
        self._mark_dirty()

        if result.success:
            self._last_ips[task["id"]] = ip
            self._log(f"[{task_name}] {result.message}")
        else:
            self._log(f"[{task_name}] 更新失败: {result.message}")
