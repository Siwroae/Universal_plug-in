"""京东云 DNS 提供商 — JDCLOUD2 签名."""

import hashlib
import hmac
import json
from datetime import UTC, datetime
from urllib.parse import quote

import requests

from .base import BaseProvider, UpdateResult


class JDCloudProvider(BaseProvider):
    name = "jdcloud"
    display_name = "京东云 DNS"
    description = "域名 DNS 解析托管在京东云时使用。"
    setup_guide = (
        "1. 登录京东云控制台 → 右上角头像 → Access Key 管理\n"
        "2. 创建 Access Key ID 和 Secret Access Key\n"
        "3. 域名需要在京东云 DNS 解析中已添加\n"
        "4. 主机记录填子域名前缀，填 @ 表示主域名本身"
    )

    SERVICE = "dns"
    API_VERSION = "v1"
    DEFAULT_REGION = "cn-north-1"

    @classmethod
    def fields(cls) -> list[dict]:
        return [
            {
                "key": "domain_name",
                "label": "主域名",
                "type": "text",
                "required": True,
                "placeholder": "例如 example.com",
                "hint": "在京东云 DNS 解析中已添加的域名",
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
                "placeholder": "在京东云 Access Key 管理中创建",
                "hint": "控制台 → 右上角头像 → Access Key 管理",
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
            {
                "key": "region",
                "label": "地域",
                "type": "text",
                "required": False,
                "placeholder": "cn-north-1",
                "hint": "默认 cn-north-1（华北），一般不需要改",
                "secret": False,
                "advanced": True,
                "example": "cn-north-1",
            },
        ]

    @classmethod
    def validate_config(cls, config: dict) -> tuple[bool, str]:
        for field in cls.fields():
            if field["required"] and not str(config.get(field["key"], "")).strip():
                return False, f"请填写「{field['label']}」"
        return True, ""

    @classmethod
    def _sha256_hex(cls, data: str) -> str:
        return hashlib.sha256(data.encode()).hexdigest()

    @classmethod
    def _hmac_sha256(cls, key: bytes, data: str) -> bytes:
        return hmac.new(key, data.encode(), hashlib.sha256).digest()

    @classmethod
    def _request(cls, config: dict, method: str, uri: str, query_params: dict | None = None, body: dict | None = None) -> dict:
        ak = config["access_key"].strip()
        sk = config["secret_key"].strip()
        region = (config.get("region") or cls.DEFAULT_REGION).strip()

        host = "dns.jdcloud-api.com"
        payload = json.dumps(body) if body else ""
        now = datetime.now(UTC)
        timestamp = now.strftime("%Y%m%dT%H%M%SZ")
        date_str = now.strftime("%Y%m%d")

        query_string = ""
        if query_params:
            query_string = "&".join(f"{quote(str(k))}={quote(str(v))}" for k, v in sorted(query_params.items()))

        signed_headers = "content-type;host;x-jdcloud-date;x-jdcloud-nonce"
        nonce = hashlib.md5(timestamp.encode()).hexdigest()[:16]

        canonical_headers = (
            f"content-type:application/json\n"
            f"host:{host}\n"
            f"x-jdcloud-date:{timestamp}\n"
            f"x-jdcloud-nonce:{nonce}\n"
        )
        hashed_payload = cls._sha256_hex(payload)

        canonical_request = (
            f"{method}\n{uri}\n{query_string}\n{canonical_headers}\n{signed_headers}\n{hashed_payload}"
        )
        hashed_canonical_request = cls._sha256_hex(canonical_request)

        credential_scope = f"{date_str}/{region}/{cls.SERVICE}/jdcloud2_request"
        string_to_sign = f"JDCLOUD2-HMAC-SHA256\n{timestamp}\n{credential_scope}\n{hashed_canonical_request}"

        k_date = cls._hmac_sha256(("JDCLOUD2" + sk).encode(), date_str)
        k_region = cls._hmac_sha256(k_date, region)
        k_service = cls._hmac_sha256(k_region, cls.SERVICE)
        k_signing = cls._hmac_sha256(k_service, "jdcloud2_request")
        signature = cls._hmac_sha256(k_signing, string_to_sign).hex()

        auth = (
            f"JDCLOUD2-HMAC-SHA256 "
            f"Credential={ak}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, "
            f"Signature={signature}"
        )

        headers = {
            "Content-Type": "application/json",
            "Host": host,
            "x-jdcloud-date": timestamp,
            "x-jdcloud-nonce": nonce,
            "Authorization": auth,
        }

        url = f"https://{host}{uri}"
        if query_string:
            url = f"{url}?{query_string}"

        resp = requests.request(
            method.upper(),
            url,
            headers=headers,
            data=payload if payload else None,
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
        if resp.status_code >= 400 and "error" not in data and "message" not in data:
            data["message"] = f"HTTP {resp.status_code}"
        return data

    @classmethod
    def _get_domain_id(cls, config: dict) -> str | None:
        domain_name = config["domain_name"].strip()
        region = (config.get("region") or cls.DEFAULT_REGION).strip()

        resp = cls._request(
            config,
            "GET",
            f"/{cls.API_VERSION}/regions/{region}/domain",
            query_params={"domainName": domain_name, "pageSize": 100},
        )
        domains = (resp.get("result", {}) or resp).get("dataList", [])
        for d in domains:
            if d.get("domainName") == domain_name:
                return d.get("id")
        return None

    @classmethod
    def update(cls, config: dict, ip: str) -> UpdateResult:
        domain_name = config["domain_name"].strip()
        record_rr = config["record_rr"].strip()
        region = (config.get("region") or cls.DEFAULT_REGION).strip()
        full_name = f"{record_rr}.{domain_name}" if record_rr != "@" else domain_name

        try:
            domain_id = cls._get_domain_id(config)
            if not domain_id:
                return UpdateResult(False, f"未找到域名 {domain_name}，请确认已在京东云 DNS 中添加")

            search_resp = cls._request(
                config,
                "GET",
                f"/{cls.API_VERSION}/regions/{region}/domain/{domain_id}/record",
                query_params={"search": record_rr, "pageSize": 100},
            )
            records = (search_resp.get("result", {}) or search_resp).get("dataList", [])

            matched = [r for r in records if r.get("hostRecord") == record_rr and r.get("type") == "A"]
            if not matched:
                create_body = {
                    "hostRecord": record_rr,
                    "type": "A",
                    "value": ip,
                    "ttl": 600,
                    "viewName": "默认",
                    "domainId": int(domain_id),
                }
                create_resp = cls._request(
                    config,
                    "POST",
                    f"/{cls.API_VERSION}/regions/{region}/domain/{domain_id}/record",
                    body=create_body,
                )
                result = create_resp.get("result", {}) or create_resp
                if result.get("data") or result.get("id"):
                    return UpdateResult(True, f"已创建 {full_name} 并更新为 {ip}", ip)
                err = create_resp.get("error", {}).get("message", "") or create_resp.get("message", "")
                return UpdateResult(False, f"创建记录失败: {err}")

            record = matched[0]
            current = record.get("value", "")
            if current == ip:
                return UpdateResult(True, f"IP 未变化 ({ip})", ip)

            update_body = {
                "hostRecord": record_rr,
                "type": "A",
                "value": ip,
                "ttl": record.get("ttl", 600),
                "id": record.get("id"),
                "domainId": int(domain_id),
            }
            record_id = record.get("id")
            update_resp = cls._request(
                config,
                "PUT",
                f"/{cls.API_VERSION}/regions/{region}/domain/{domain_id}/record/{record_id}",
                body=update_body,
            )
            if update_resp.get("status_code", 200) < 400 and "error" not in update_resp:
                return UpdateResult(True, f"已更新 {full_name} 为 {ip}", ip)
            err = (update_resp.get("error") or {}).get("message", "") or update_resp.get("message", "")
            return UpdateResult(False, f"更新记录失败: {err}")

        except Exception as exc:
            return UpdateResult(False, str(exc))
