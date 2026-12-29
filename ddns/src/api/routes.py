"""REST API routes."""

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from src.api.auth import get_current_token, hash_password, verify_password
from src.core.config import create_task, save_config
from src.core.ip_detector import clear_ip_cache, get_public_ip
from src.core.models import TaskDict
from src.core.service import DDNSService
from src.providers import PROVIDER_LIST, get_provider

router = APIRouter()


# ── Pydantic models ──

class LoginRequest(BaseModel):
    username: str
    password: str


class TaskCreate(BaseModel):
    name: str
    provider: str
    interval: int = 300
    enabled: bool = True
    config: dict[str, str] = {}


class TaskUpdate(TaskCreate):
    pass


class SettingsUpdate(BaseModel):
    minimize_to_tray: bool | None = None
    start_minimized: bool | None = None
    auto_start_service: bool | None = None
    boot_autostart: bool | None = None
    web_port: int | None = None
    web_bind_lan: bool | None = None
    web_auth: bool | None = None
    web_username: str | None = None
    web_password: str | None = None


class ChangePassword(BaseModel):
    old_password: str
    new_password: str


# ── Helpers ──

def _state(request: Request):
    from src.api.server import AppState
    return request.app.state.state


def _service(request: Request) -> DDNSService:
    state = _state(request)
    if state.service is None:
        state.service = DDNSService(
            log_callback=state.log,
            persist_callback=lambda: save_config(state.config),
        )
        state.service.set_tasks(state.config["tasks"])
    return state.service


# ── Auth ──

@router.post("/login")
def api_login(body: LoginRequest, request: Request) -> dict:
    state = _state(request)
    settings = state.config["settings"]

    if not settings.get("web_auth", False):
        return {"success": True, "token": "", "message": "认证未启用"}

    stored_user = settings.get("web_username", "admin")
    stored_pass = settings.get("web_password", "")

    if not stored_user or not stored_pass:
        raise HTTPException(400, "未配置用户名和密码")

    if body.username != stored_user:
        raise HTTPException(401, "用户名或密码错误")

    if not verify_password(body.password, stored_pass):
        raise HTTPException(401, "用户名或密码错误")

    from src.api.auth import generate_token
    token = generate_token()
    state._sessions.add(token)
    return {"success": True, "token": token, "message": "登录成功"}


@router.post("/change-password")
def api_change_password(body: ChangePassword, request: Request, token: str = Depends(get_current_token)) -> dict:
    state = _state(request)
    settings = state.config["settings"]

    if not settings.get("web_auth", False):
        raise HTTPException(400, "Web 认证未启用")

    stored_pass = settings.get("web_password", "")
    if not verify_password(body.old_password, stored_pass):
        raise HTTPException(401, "当前密码错误")

    if len(body.new_password) < 4:
        raise HTTPException(400, "新密码不能少于 4 位")

    settings["web_password"] = hash_password(body.new_password)
    save_config(state.config)
    return {"success": True, "message": "密码修改成功"}


# ── Status ──

@router.get("/status")
def api_status(request: Request, token: str = Depends(get_current_token)) -> dict:
    state = _state(request)
    svc = _service(request)
    return {
        "public_ip": state.public_ip,
        "ip_error": state.ip_error,
        "service_running": svc.running,
        "task_count": len(state.config["tasks"]),
    }


# ── IP ──

@router.post("/ip/refresh")
def api_refresh_ip(request: Request, token: str = Depends(get_current_token)) -> dict:
    state = _state(request)
    try:
        clear_ip_cache()
        ip = get_public_ip(force=True)
        state.public_ip = ip
        state.ip_error = None
        state.config["settings"]["last_public_ip"] = ip
        save_config(state.config)
        return {"success": True, "ip": ip}
    except Exception as e:
        state.ip_error = str(e)
        return {"success": False, "error": str(e)}


# ── Providers ──

@router.get("/providers")
def api_providers(token: str = Depends(get_current_token)) -> list[dict]:
    result = []
    for provider_cls in PROVIDER_LIST:
        result.append({
            "name": provider_cls.name,
            "display_name": provider_cls.display_name,
            "description": provider_cls.description,
            "setup_guide": provider_cls.setup_guide,
            "fields": provider_cls.fields(),
        })
    return result


# ── Tasks ──

@router.get("/tasks")
def api_list_tasks(request: Request, token: str = Depends(get_current_token)) -> list[TaskDict]:
    return _state(request).config["tasks"]


@router.post("/tasks")
def api_create_task(body: TaskCreate, request: Request, token: str = Depends(get_current_token)) -> TaskDict:
    state = _state(request)
    provider = get_provider(body.provider)
    if not provider:
        raise HTTPException(400, f"未知服务商: {body.provider}")
    valid, err = provider.validate_config(body.config)
    if not valid:
        raise HTTPException(400, err)
    task = create_task(
        name=body.name,
        provider=body.provider,
        provider_config=body.config,
        interval=body.interval,
        enabled=body.enabled,
    )
    state.config["tasks"].append(task)
    save_config(state.config)
    svc = _service(request)
    svc.set_tasks(state.config["tasks"])
    state.log(f"任务添加成功: {body.name}")
    return task


@router.put("/tasks/{task_id}")
def api_update_task(task_id: str, body: TaskUpdate, request: Request, token: str = Depends(get_current_token)) -> TaskDict:
    state = _state(request)
    task = next((t for t in state.config["tasks"] if t["id"] == task_id), None)
    if not task:
        raise HTTPException(404, "任务不存在")
    provider = get_provider(body.provider)
    if not provider:
        raise HTTPException(400, f"未知服务商: {body.provider}")
    valid, err = provider.validate_config(body.config)
    if not valid:
        raise HTTPException(400, err)
    task.update({
        "name": body.name,
        "provider": body.provider,
        "interval": body.interval,
        "enabled": body.enabled,
        "config": body.config,
    })
    save_config(state.config)
    svc = _service(request)
    svc.set_tasks(state.config["tasks"])
    state.log(f"已更新任务: {body.name}")
    return task


@router.delete("/tasks/{task_id}")
def api_delete_task(task_id: str, request: Request, token: str = Depends(get_current_token)) -> dict:
    state = _state(request)
    task = next((t for t in state.config["tasks"] if t["id"] == task_id), None)
    if not task:
        raise HTTPException(404, "任务不存在")
    state.config["tasks"][:] = [t for t in state.config["tasks"] if t["id"] != task_id]
    save_config(state.config)
    svc = _service(request)
    svc.set_tasks(state.config["tasks"])
    state.log(f"已删除任务: {task.get('name', '')}")
    return {"ok": True}


@router.post("/tasks/{task_id}/run")
def api_run_task(task_id: str, request: Request, token: str = Depends(get_current_token)) -> dict:
    _service(request).update_now(task_id)
    return {"ok": True}


# ── Service control ──

@router.post("/service/start")
def api_start_service(request: Request, token: str = Depends(get_current_token)) -> dict:
    state = _state(request)
    svc = _service(request)
    svc.set_tasks(state.config["tasks"])
    svc.start()
    return {"running": True}


@router.post("/service/stop")
def api_stop_service(request: Request, token: str = Depends(get_current_token)) -> dict:
    _service(request).stop()
    return {"running": False}


# ── Settings ──

@router.get("/settings")
def api_get_settings(request: Request, token: str = Depends(get_current_token)) -> dict:
    settings = _state(request).config["settings"]
    result = dict(settings)
    result.pop("web_password", None)
    return result


@router.put("/settings")
def api_update_settings(body: SettingsUpdate, request: Request, token: str = Depends(get_current_token)) -> dict:
    state = _state(request)
    updates = body.model_dump(exclude_none=True)
    if "web_password" in updates and updates["web_password"]:
        updates["web_password"] = hash_password(updates["web_password"])

    boot_changed = "boot_autostart" in updates or "start_minimized" in updates
    state.config["settings"].update(updates)

    if boot_changed:
        from src.core.autostart import set_autostart

        enabled = bool(state.config["settings"].get("boot_autostart", False))
        minimized = bool(state.config["settings"].get("start_minimized", False))
        ok, msg = set_autostart(enabled, minimized=minimized)
        if not ok:
            raise HTTPException(400, msg)

    save_config(state.config)
    result = dict(state.config["settings"])
    result.pop("web_password", None)
    return result


# ── Logs (SSE) ──

@router.get("/logs")
async def api_logs(request: Request, token: str = Depends(get_current_token)) -> EventSourceResponse:
    state = _state(request)

    async def event_stream():
        while True:
            try:
                while True:
                    msg = state.log_queue.get_nowait()
                    yield {"data": msg}
            except Exception:
                pass
            await asyncio.sleep(0.5)

    return EventSourceResponse(event_stream())
