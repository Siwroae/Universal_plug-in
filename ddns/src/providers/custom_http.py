"""Generic HTTP DDNS provider for custom update URLs."""

import requests

from .base import BaseProvider, UpdateResult


class CustomHTTPProvider(BaseProvider):
    name = "custom_http"
    display_name = "自定义 HTTP"
    description = "路由器或其他服务商提供的 HTTP 更新接口，适合高级用户。"
    setup_guide = (
        "1. 从服务商文档中找到 DDNS 更新 URL\n"
        "2. URL 中必须包含 {ip}，程序会自动替换为当前公网 IP\n"
        "3. 如有需要可加入 {hostname} 占位符\n"
        "4. 成功关键字默认为 OK，可按服务商文档修改"
    )

    @classmethod
    def fields(cls) -> list[dict]:
        return [
            {
                "key": "update_url",
                "label": "更新地址 (URL)",
                "type": "text",
                "required": True,
                "placeholder": "https://example.com/nic/update?myip={ip}",
                "hint": "必须包含 {ip}，程序运行时会自动替换为当前公网 IP",
                "secret": False,
            },
            {
                "key": "hostname",
                "label": "主机名（可选）",
                "type": "text",
                "required": False,
                "placeholder": "如果 URL 中有 {hostname} 则填写",
                "hint": "仅当更新 URL 包含 {hostname} 占位符时需要填写",
                "secret": False,
                "advanced": True,
            },
            {
                "key": "success_keyword",
                "label": "成功关键字（可选）",
                "type": "text",
                "required": False,
                "placeholder": "默认 OK",
                "hint": "服务商返回内容中包含此文字即视为更新成功",
                "secret": False,
                "advanced": True,
            },
        ]

    @classmethod
    def validate_config(cls, config: dict) -> tuple[bool, str]:
        if not str(config.get("update_url", "")).strip():
            return False, "请填写更新地址 (URL)"
        if "{ip}" not in config["update_url"]:
            return False, "更新地址必须包含 {ip}，程序才能填入当前 IP"
        return True, ""

    @classmethod
    def update(cls, config: dict, ip: str) -> UpdateResult:
        url_template = config["update_url"].strip()
        hostname = config.get("hostname", "").strip()
        success_keyword = (config.get("success_keyword") or "OK").strip()

        url = url_template.replace("{ip}", ip).replace("{hostname}", hostname)

        try:
            resp = requests.get(url, timeout=15)
            text = resp.text.strip()
            if resp.ok and (not success_keyword or success_keyword.lower() in text.lower()):
                return UpdateResult(True, f"已更新为 {ip}", ip)
            return UpdateResult(False, f"更新失败: {text[:200]}")
        except Exception as exc:
            return UpdateResult(False, str(exc))
