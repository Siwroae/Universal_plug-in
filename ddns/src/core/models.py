"""Shared data models and type definitions."""

from typing import TypedDict


class FieldDef(TypedDict, total=False):
    key: str
    label: str
    type: str
    required: bool
    placeholder: str
    secret: bool
    hint: str
    options: list[str]
    advanced: bool
    example: str


class TaskDict(TypedDict):
    id: str
    name: str
    provider: str
    config: dict[str, str]
    interval: int
    enabled: bool
    last_ip: str
    last_update: str
    last_status: str


class AppSettings(TypedDict, total=False):
    minimize_to_tray: bool
    start_minimized: bool
    auto_start_service: bool
    boot_autostart: bool
    last_public_ip: str
    web_port: int
    web_bind_lan: bool
    web_auth: bool
    web_username: str
    web_password: str


class AppConfig(TypedDict):
    tasks: list[TaskDict]
    settings: AppSettings


class TaskFormData(TypedDict):
    name: str
    provider: str
    interval: int
    enabled: bool
    config: dict[str, str]
