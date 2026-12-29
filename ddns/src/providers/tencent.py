"""Tencent Cloud DNSPod provider."""

import hashlib
import hmac
import json
import time

import requests

from .base import BaseProvider, UpdateResult


class TencentProvider(BaseProvider):
    name = "tencent"
    display_name = "腾讯云 DNSPod"
    description = "域名在腾讯云购买或 DNS 解析托管在 DNSPod 时使用。"
    setup_guide = (
        "1. 登录腾讯云控制台 → 访问管理 → API 密钥管理\n"
        "2. 创建 SecretId 和 SecretKey\n"
        "3. 主域名填 example.com\n"
        "4. 主机记录填 home 或 @（@ 表示主域名本身）"
    )

    @classmethod
    def fields(cls) -> list[dict]:
        return [
            {
                "key": "domain",
                "label": "主域名",
                "type": "text",
                "required": True,
                "placeholder": "例如 example.com",
                "hint": "你在腾讯云托管的根域名，不包含子域名前缀",
                "secret": False,
            },
            {
                "key": "sub_domain",
                "label": "主机记录",
                "type": "text",
                "required": True,
                "placeholder": "home 或 @",
                "hint": "要更新的子域名前缀。@ 代表主域名，home 代表 home.example.com",
                "secret": False,
            },
            {
                "key": "secret_id",
                "label": "SecretId",
                "type": "password",
                "required": True,
                "placeholder": "在腾讯云 API 密钥管理中获取",
                "hint": "腾讯云控制台 → 访问管理 → API 密钥管理",
                "secret": True,
            },
            {
                "key": "secret_key",
                "label": "SecretKey",
                "type": "password",
                "required": True,
                "placeholder": "与 SecretId 配对使用",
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
    def _sign(cls, secret_key: str, payload: str, timestamp: int) -> str:
        date = time.strftime("%Y-%m-%d", time.gmtime(timestamp))
        service = "dnspod"
        host = "dnspod.tencentcloudapi.com"
        algorithm = "TC3-HMAC-SHA256"
        http_request_method = "POST"
        canonical_uri = "/"
        canonical_querystring = ""
        canonical_headers = f"content-type:application/json; charset=utf-8\nhost:{host}\n"
        signed_headers = "content-type;host"
        hashed_request_payload = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        canonical_request = (
            f"{http_request_method}\n{canonical_uri}\n{canonical_querystring}\n"
            f"{canonical_headers}\n{signed_headers}\n{hashed_request_payload}"
        )
        credential_scope = f"{date}/{service}/tc3_request"
        hashed_canonical_request = hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()
        string_to_sign = f"{algorithm}\n{timestamp}\n{credential_scope}\n{hashed_canonical_request}"

        def _hmac_sha256(key: bytes, msg: str) -> bytes:
            return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

        secret_date = _hmac_sha256(("TC3" + secret_key).encode("utf-8"), date)
        secret_service = _hmac_sha256(secret_date, service)
        secret_signing = _hmac_sha256(secret_service, "tc3_request")
        signature = hmac.new(secret_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        return signature

    @classmethod
    def _call(cls, config: dict, action: str, params: dict) -> dict:
        secret_id = config["secret_id"].strip()
        secret_key = config["secret_key"].strip()
        host = "dnspod.tencentcloudapi.com"
        timestamp = int(time.time())
        payload = json.dumps(params, separators=(",", ":"))
        signature = cls._sign(secret_key, payload, timestamp)
        date = time.strftime("%Y-%m-%d", time.gmtime(timestamp))
        authorization = (
            "TC3-HMAC-SHA256 "
            f"Credential={secret_id}/{date}/dnspod/tc3_request, "
            "SignedHeaders=content-type;host, "
            f"Signature={signature}"
        )
        headers = {
            "Authorization": authorization,
            "Content-Type": "application/json; charset=utf-8",
            "Host": host,
            "X-TC-Action": action,
            "X-TC-Timestamp": str(timestamp),
            "X-TC-Version": "2021-03-23",
            "X-TC-Region": "",
        }
        resp = requests.post(f"https://{host}", headers=headers, data=payload, timeout=15)
        return resp.json()

    @classmethod
    def update(cls, config: dict, ip: str) -> UpdateResult:
        domain = config["domain"].strip()
        sub_domain = config["sub_domain"].strip()
        record_type = (config.get("record_type") or "A").strip().upper()

        try:
            describe = cls._call(
                config,
                "DescribeRecordList",
                {"Domain": domain, "Subdomain": sub_domain, "RecordType": record_type},
            )
            response = describe.get("Response", {})
            if "Error" in response:
                return UpdateResult(False, response["Error"].get("Message", "查询失败"))

            records = response.get("RecordList", [])
            if not records:
                create = cls._call(
                    config,
                    "CreateRecord",
                    {
                        "Domain": domain,
                        "SubDomain": sub_domain,
                        "RecordType": record_type,
                        "RecordLine": "默认",
                        "Value": ip,
                        "TTL": 600,
                    },
                )
                create_resp = create.get("Response", {})
                if "RecordId" in create_resp:
                    return UpdateResult(True, f"已创建记录并更新为 {ip}", ip)
                err = create_resp.get("Error", {}).get("Message", "创建失败")
                return UpdateResult(False, err)

            record = records[0]
            if record.get("Value") == ip:
                return UpdateResult(True, f"IP 未变化 ({ip})", ip)

            update = cls._call(
                config,
                "ModifyRecord",
                {
                    "Domain": domain,
                    "RecordId": record["RecordId"],
                    "SubDomain": sub_domain,
                    "RecordType": record_type,
                    "RecordLine": record.get("Line", "默认"),
                    "Value": ip,
                    "TTL": 600,
                },
            )
            update_resp = update.get("Response", {})
            if "RecordId" in update_resp:
                return UpdateResult(True, f"已更新为 {ip}", ip)
            err = update_resp.get("Error", {}).get("Message", "更新失败")
            return UpdateResult(False, err)
        except Exception as exc:
            return UpdateResult(False, str(exc))
