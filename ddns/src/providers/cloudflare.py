"""Cloudflare DNS provider."""

import requests

from .base import BaseProvider, UpdateResult


class CloudflareProvider(BaseProvider):
    name = "cloudflare"
    display_name = "Cloudflare"
    description = "全球最大 CDN 服务商，域名已托管在 Cloudflare 时推荐使用。"
    setup_guide = (
        "1. 登录 Cloudflare 控制台，选择你的域名\n"
        "2. 右侧「API」区域找到 Zone ID 并复制\n"
        "3. 进入「我的个人资料 → API 令牌」，创建令牌\n"
        "   权限选择：区域 - DNS - 编辑\n"
        "4. 记录名称填完整子域名，如 home.example.com"
    )

    @classmethod
    def fields(cls) -> list[dict]:
        return [
            {
                "key": "record_name",
                "label": "要更新的域名",
                "type": "text",
                "required": True,
                "placeholder": "例如 home.example.com",
                "hint": "填写完整的子域名，即你希望指向你家宽带的那个地址",
                "secret": False,
            },
            {
                "key": "api_token",
                "label": "API 令牌",
                "type": "password",
                "required": True,
                "placeholder": "在 Cloudflare 创建的 API Token",
                "hint": "需要「区域 - DNS - 编辑」权限，不要用全局 API Key",
                "secret": True,
            },
            {
                "key": "zone_id",
                "label": "Zone ID",
                "type": "text",
                "required": True,
                "placeholder": "32 位字符串",
                "hint": "在 Cloudflare 域名概览页面右侧可以找到",
                "secret": False,
            },
            {
                "key": "record_type",
                "label": "记录类型",
                "type": "select",
                "required": False,
                "options": ["A", "AAAA"],
                "placeholder": "A",
                "hint": "家庭宽带一般选 A（IPv4），有公网 IPv6 时选 AAAA",
                "secret": False,
                "advanced": True,
            },
        ]

    @classmethod
    def validate_config(cls, config: dict) -> tuple[bool, str]:
        for field in cls.fields():
            if field["required"] and not str(config.get(field["key"], "")).strip():
                return False, f"请填写「{field['label']}」"
        return True, ""

    @classmethod
    def _headers(cls, token: str) -> dict:
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    @classmethod
    def update(cls, config: dict, ip: str) -> UpdateResult:
        token = config["api_token"].strip()
        zone_id = config["zone_id"].strip()
        record_name = config["record_name"].strip()
        record_type = (config.get("record_type") or "A").strip().upper()

        headers = cls._headers(token)
        base = "https://api.cloudflare.com/client/v4"

        try:
            resp = requests.get(
                f"{base}/zones/{zone_id}/dns_records",
                headers=headers,
                params={"name": record_name, "type": record_type},
                timeout=15,
            )
            data = resp.json()
            if not data.get("success"):
                return UpdateResult(False, data.get("errors", [{"message": "未知错误"}])[0].get("message", "请求失败"))

            records = data.get("result", [])
            if not records:
                create_resp = requests.post(
                    f"{base}/zones/{zone_id}/dns_records",
                    headers=headers,
                    json={
                        "type": record_type,
                        "name": record_name,
                        "content": ip,
                        "ttl": 120,
                        "proxied": False,
                    },
                    timeout=15,
                )
                create_data = create_resp.json()
                if create_data.get("success"):
                    return UpdateResult(True, f"已创建记录并更新为 {ip}", ip)
                err = create_data.get("errors", [{"message": "创建失败"}])[0].get("message", "创建失败")
                return UpdateResult(False, err)

            record_id = records[0]["id"]
            if records[0].get("content") == ip:
                return UpdateResult(True, f"IP 未变化 ({ip})", ip)

            patch_resp = requests.patch(
                f"{base}/zones/{zone_id}/dns_records/{record_id}",
                headers=headers,
                json={"content": ip, "ttl": 120},
                timeout=15,
            )
            patch_data = patch_resp.json()
            if patch_data.get("success"):
                return UpdateResult(True, f"已更新为 {ip}", ip)
            err = patch_data.get("errors", [{"message": "更新失败"}])[0].get("message", "更新失败")
            return UpdateResult(False, err)
        except Exception as exc:
            return UpdateResult(False, str(exc))
