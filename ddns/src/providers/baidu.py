"""百度智能云 DNS 提供商 — BCE 签名 V1."""

import hashlib
import hmac
import json
from datetime import UTC, datetime
from urllib.parse import quote

import requests

from .base import BaseProvider, UpdateResult


class BaiduCloudProvider(BaseProvider):
    name = "baidu"
    display_name = "百度智能云 DNS"
    description = "域名 DNS 解析托管在百度智能云时使用。"
    setup_guide = (
        "1. 登录百度智能云控制台 → 安全认证 → Access Key\n"
        "2. 创建或查看 Access Key ID 和 Secret Access Key\n"
        "3. 在控制台 → 域名服务 → 域名管理，找到要管理的域名\n"
        "4. 如果有二级域名，主机记录填前缀部分即可（如 home）"
    )

    EXPIRE_SECONDS = 1800

    @classmethod
    def fields(cls) -> list[dict]:
        return [
            {
                "key": "domain_name",
                "label": "主域名",
                "type": "text",
                "required": True,
                "placeholder": "例如 example.com",
                "hint": "在百度智能云域名服务中已托管的完整域名",
                "secret": False,
            },
            {
                "key": "record_rr",
                "label": "主机记录",
                "type": "text",
                "required": True,
                "placeholder": "例如 home 或 @",
                "hint": "子域名前缀，填 @ 表示直接更新主域名本身",
                "secret": False,
                "example": "home",
            },
            {
                "key": "access_key",
                "label": "Access Key ID",
                "type": "password",
                "required": True,
                "placeholder": "在百度智能云安全认证中创建",
                "hint": "控制台 → 右上角头像 → 安全认证 → Access Key",
                "secret": True,
            },
            {
                "key": "secret_key",
                "label": "Secret Access Key",
                "type": "password",
                "required": True,
                "placeholder": "与 Access Key ID 配对",
                "hint": "请妥善保管，不要泄露给他人",
                "secret": True,
            },
        ]

    @classmethod
    def validate_config(cls, config: dict) -> tuple[bool, str]:
        for field in cls.fields():
            if field["required"] and not str(config.get(field["key"], "")).strip():
                return False, f"请填写「{field['label']}」"
        return True, ""

    @classmethod
    def _sign(cls, secret_key: str, string_to_sign: str) -> str:
        return hmac.new(secret_key.encode(), string_to_sign.encode(), hashlib.sha256).hexdigest()

    @classmethod
    def _request(cls, config: dict, method: str, uri: str, params: dict | None = None, body: dict | None = None) -> dict:
        host = "dns.baidubce.com"
        ak = config["access_key"].strip()
        sk = config["secret_key"].strip()
        payload = json.dumps(body) if body else ""
        timestamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

        auth_prefix = f"bce-auth-v1/{ak}/{timestamp}/{cls.EXPIRE_SECONDS}"
        signing_key = cls._sign(sk, auth_prefix)

        canonical_uri = uri
        canonical_query = ""
        if params:
            canonical_query = "&".join(f"{quote(str(k), safe='')}={quote(str(v), safe='')}" for k, v in sorted(params.items()))

        canonical_headers = f"host:{host}\nx-bce-date:{timestamp}"
        signed_headers = "host;x-bce-date"

        canonical_request = f"{method}\n{canonical_uri}\n{canonical_query}\n{canonical_headers}"
        signature = cls._sign(signing_key, canonical_request)

        auth = f"{auth_prefix}/host%3Bx-bce-date/{signature}"

        headers = {
            "Content-Type": "application/json",
            "Host": host,
            "x-bce-date": timestamp,
            "Authorization": auth,
        }

        url = f"https://{host}{uri}"
        if params:
            url = f"{url}?{canonical_query}"

        resp = requests.request(
            method.upper(),
            url,
            headers=headers,
            data=payload.encode() if payload else None,
            timeout=15,
        )
        if resp.text:
            try:
                data = resp.json()
            except ValueError:
                data = {"message": resp.text, "status_code": resp.status_code}
        else:
            data = {"status_code": resp.status_code}
        data.setdefault("status_code", resp.status_code)
        if resp.status_code >= 400 and "message" not in data:
            data["message"] = f"HTTP {resp.status_code}"
        return data

    @classmethod
    def update(cls, config: dict, ip: str) -> UpdateResult:
        domain = config["domain_name"].strip()
        record_rr = config["record_rr"].strip()
        record_name = f"{record_rr}.{domain}" if record_rr != "@" else domain

        try:
            records_resp = cls._request(config, "GET", f"/v1/dns/zone/{domain}/record", params={"rr": record_rr, "type": "A"})
            records = records_resp.get("records", [])

            if not records:
                create_body = {
                    "rr": record_rr,
                    "type": "A",
                    "value": ip,
                    "ttl": 600,
                }
                created = cls._request(config, "POST", f"/v1/dns/zone/{domain}/record", body=create_body)
                if created.get("status_code", 200) >= 400 or created.get("code"):
                    return UpdateResult(False, created.get("message", "创建记录失败"))
                return UpdateResult(True, f"已创建 {record_name} 并更新为 {ip}", ip)

            record = records[0]
            current = record.get("value", "")
            if current == ip:
                return UpdateResult(True, f"IP 未变化 ({ip})", ip)

            update_body = {
                "rr": record_rr,
                "type": "A",
                "value": ip,
                "ttl": record.get("ttl", 600),
            }
            record_id = record.get("recordId") or record.get("id")
            updated = cls._request(config, "PUT", f"/v1/dns/zone/{domain}/record/{record_id}", body=update_body)
            if updated.get("status_code", 200) >= 400 or updated.get("code"):
                return UpdateResult(False, updated.get("message", "更新记录失败"))
            return UpdateResult(True, f"已更新 {record_name} 为 {ip}", ip)

        except Exception as exc:
            return UpdateResult(False, str(exc))
