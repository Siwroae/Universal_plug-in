"""Huawei Cloud DNS provider."""

import hashlib
import hmac
import json
from datetime import UTC, datetime
from urllib.parse import quote

import requests

from .base import BaseProvider, UpdateResult


class HuaweiProvider(BaseProvider):
    name = "huawei"
    display_name = "华为云 DNS"
    description = "域名 DNS 解析托管在华为云时使用。"
    setup_guide = (
        "1. 登录华为云控制台 → 我的凭证 → 访问密钥\n"
        "2. 创建 Access Key 和 Secret Key\n"
        "3. 在云解析服务中找到 Zone ID\n"
        "4. 记录名称填完整子域名，末尾会自动补全「.」"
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
                "hint": "填写完整的子域名，程序会自动处理末尾的点号",
                "secret": False,
            },
            {
                "key": "zone_id",
                "label": "Zone ID",
                "type": "text",
                "required": True,
                "placeholder": "在云解析控制台查看",
                "hint": "华为云控制台 → 云解析服务 → 公网域名 → 选择域名后可见",
                "secret": False,
            },
            {
                "key": "access_key",
                "label": "Access Key",
                "type": "password",
                "required": True,
                "placeholder": "在华为云访问密钥中创建",
                "hint": "华为云控制台 → 我的凭证 → 访问密钥",
                "secret": True,
            },
            {
                "key": "secret_key",
                "label": "Secret Key",
                "type": "password",
                "required": True,
                "placeholder": "与 Access Key 配对",
                "hint": "请妥善保管，不要泄露给他人",
                "secret": True,
            },
            {
                "key": "record_type",
                "label": "记录类型",
                "type": "select",
                "required": False,
                "options": ["A", "AAAA"],
                "placeholder": "A",
                "hint": "家庭宽带一般选 A（IPv4）",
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
    def _canonical_request(cls, method: str, uri: str, query: str, headers: dict, payload: str) -> str:
        signed_headers = ";".join(sorted(headers.keys()))
        canonical_headers = "".join(f"{k}:{headers[k]}\n" for k in sorted(headers.keys()))
        hashed_payload = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return (
            f"{method}\n{uri}\n{query}\n{canonical_headers}\n{signed_headers}\n{hashed_payload}"
        )

    @classmethod
    def _sign(cls, secret: str, string_to_sign: str) -> str:
        return hmac.new(secret.encode("utf-8"), string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    @classmethod
    def _request(cls, config: dict, method: str, uri: str, query: str = "", body: dict | None = None) -> dict:
        host = "dns.myhuaweicloud.com"
        access_key = config["access_key"].strip()
        secret_key = config["secret_key"].strip()
        payload = json.dumps(body) if body else ""
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        headers = {
            "content-type": "application/json",
            "host": host,
            "x-sdk-date": timestamp,
        }
        canonical_request = cls._canonical_request(method, uri, query, headers, payload)
        string_to_sign = f"SDK-HMAC-SHA256\n{timestamp}\n{hashlib.sha256(canonical_request.encode('utf-8')).hexdigest()}"
        signature = cls._sign(secret_key, string_to_sign)
        signed_headers = ";".join(sorted(headers.keys()))
        authorization = (
            f"SDK-HMAC-SHA256 Access={access_key}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        req_headers = {
            "Content-Type": "application/json",
            "Host": host,
            "X-Sdk-Date": timestamp,
            "Authorization": authorization,
        }
        url = f"https://{host}{uri}"
        if query:
            url = f"{url}?{query}"
        resp = requests.request(method, url, headers=req_headers, data=payload or None, timeout=15)
        if resp.text:
            return resp.json()
        return {"status_code": resp.status_code}

    @classmethod
    def update(cls, config: dict, ip: str) -> UpdateResult:
        zone_id = config["zone_id"].strip()
        record_name = config["record_name"].strip()
        if not record_name.endswith("."):
            record_name += "."
        record_type = (config.get("record_type") or "A").strip().upper()

        try:
            query = quote(f"name={record_name}&type={record_type}", safe="=&")
            records = cls._request(config, "GET", f"/v2/zones/{zone_id}/recordsets", query=query)
            recordsets = records.get("recordsets", [])

            if not recordsets:
                create_body = {
                    "name": record_name,
                    "type": record_type,
                    "records": [ip],
                    "ttl": 300,
                }
                created = cls._request(config, "POST", f"/v2/zones/{zone_id}/recordsets", body=create_body)
                if created.get("id"):
                    return UpdateResult(True, f"已创建记录并更新为 {ip}", ip)
                return UpdateResult(False, created.get("message", "创建记录失败"))

            record = recordsets[0]
            current = (record.get("records") or [""])[0]
            if current == ip:
                return UpdateResult(True, f"IP 未变化 ({ip})", ip)

            update_body = {
                "records": [ip],
                "ttl": record.get("ttl", 300),
            }
            updated = cls._request(
                config,
                "PUT",
                f"/v2/zones/{zone_id}/recordsets/{record['id']}",
                body=update_body,
            )
            if updated.get("id") or updated.get("records"):
                return UpdateResult(True, f"已更新为 {ip}", ip)
            return UpdateResult(False, updated.get("message", "更新记录失败"))
        except Exception as exc:
            return UpdateResult(False, str(exc))
