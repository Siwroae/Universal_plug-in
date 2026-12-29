"""Web 认证模块.

提供基于 Bearer Token 的简易认证:
- 登录验证用户名/密码，返回 token
- 所有受保护 API 需要 Authorization: Bearer <token> 请求头
"""

import hashlib
import secrets
import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

security = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """对密码做 SHA-256 哈希，用于存储到配置文件."""
    return hashlib.sha256(password.encode()).hexdigest()


def verify_password(password: str, stored_hash: str) -> bool:
    """验证密码是否匹配存储的哈希."""
    return hash_password(password) == stored_hash


def generate_token() -> str:
    """生成随机会话 token."""
    return secrets.token_urlsafe(32)


def get_current_token(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)] = None,
) -> str:
    """从请求中提取并验证 Bearer token 或查询参数.

    作为 FastAPI 依赖注入使用。
    SSE 连接无法自定义请求头，可通过 ?token=xxx 查询参数传递。
    """
    from src.api.server import AppState

    state: AppState = request.app.state.state
    settings = state.config["settings"]

    if not settings.get("web_auth", False):
        return ""  # 认证未启用，放行所有请求

    token = None
    if credentials is not None:
        token = credentials.credentials
    elif "token" in request.query_params:
        token = request.query_params["token"]

    if not token or token not in state._sessions:
        raise HTTPException(401, "登录已过期，请重新登录")

    return token
