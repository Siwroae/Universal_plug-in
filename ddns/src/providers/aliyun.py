"""Aliyun DNS provider."""

import base64
import hashlib
import hmac
import uuid
from datetime import UTC, datetime
from urllib.parse import quote

import requests

from .base import BaseProvider, UpdateResult


class AliyunProvider(BaseProvider):
    name = "aliyun"
    display_name = "阿里云 DNS"
    description = "域名在阿里云购买或 DNS 解析托管在阿里云时使用。"
    setup_guide = (
        "1. 登录阿里云控制台 → 访问控制 → 用户 → 创建 AccessKey\n"
        "2. 确保该账号有「云解析 DNS」的读写权限\n"
        "3. 主域名填 example.com（不含子域名前缀）\n"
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
                "hint": "你在阿里云托管的根域名，不包含 www 或 home 等前缀",
                "secret": False,
            },
            {
                "key": "rr",
                "label": "主机记录",
                "type": "text",
                "required": True,
                "placeholder": "home 或 @",
                "hint": "要更新的子域名前缀。@ 代表主域名本身，home 代表 home.example.com",
                "secret": False,
            },
            {
                "key": "access_key_id",
                "label": "AccessKey ID",
                "type": "password",
                "required": True,
                "placeholder": "在阿里云访问控制中创建",
                "hint": "登录阿里云 → 右上角头像 → AccessKey 管理",
                "secret": True,
            },
            {
                "key": "access_key_secret",
                "label": "AccessKey Secret",
                "type": "password",
                "required": True,
                "placeholder": "创建 AccessKey 时一并获得",
                "hint": "Secret 只显示一次，请妥善保存",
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
    def _percent_encode(cls, value: str) -> str:
        return quote(str(value), safe="~")

    @classmethod
    def _sign(cls, params: dict, secret: str) -> str:
        sorted_params = sorted(params.items())
        query = "&".join(f"{cls._percent_encode(k)}={cls._percent_encode(v)}" for k, v in sorted_params)
        string_to_sign = f"GET&{cls._percent_encode('/')}&{cls._percent_encode(query)}"
        digest = hmac.new(
            (secret + "&").encode("utf-8"),
            string_to_sign.encode("utf-8"),
            hashlib.sha1,
        ).digest()
        return base64.b64encode(digest).decode("utf-8")

    @classmethod
    def _request(cls, config: dict, action: str, extra: dict) -> dict:
        params = {
            "Format": "JSON",
            "Version": "2015-01-09",
            "AccessKeyId": config["access_key_id"].strip(),
            "SignatureMethod": "HMAC-SHA1",
            "Timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "SignatureVersion": "1.0",
            "SignatureNonce": str(uuid.uuid4()),
            "Action": action,
            **extra,
        }
        params["Signature"] = cls._sign(params, config["access_key_secret"].strip())
        resp = requests.get("https://alidns.aliyuncs.com/", params=params, timeout=15)
        return resp.json()

    @classmethod
    def update(cls, config: dict, ip: str) -> UpdateResult:
        domain = config["domain"].strip()
        rr = config["rr"].strip()
        record_type = (config.get("record_type") or "A").strip().upper()

        try:
            describe = cls._request(
                config,
                "DescribeDomainRecords",
                {
                    "DomainName": domain,
                    "RRKeyWord": rr,
                    "TypeKeyWord": record_type,
                    "SearchMode": "EXACT",
                },
            )
            if "Code" in describe:
                return UpdateResult(False, describe.get("Message", "查询记录失败"))

            records = [
                r
                for r in describe.get("DomainRecords", {}).get("Record", [])
                if r.get("RR") == rr and r.get("Type") == record_type
            ]
            if not records:
                create = cls._request(
                    config,
                    "AddDomainRecord",
                    {"DomainName": domain, "RR": rr, "Type": record_type, "Value": ip, "TTL": 600},
                )
                if "RecordId" in create:
                    return UpdateResult(True, f"已创建记录并更新为 {ip}", ip)
                return UpdateResult(False, create.get("Message", "创建记录失败"))

            record = records[0]
            if record.get("Value") == ip:
                return UpdateResult(True, f"IP 未变化 ({ip})", ip)

            update = cls._request(
                config,
                "UpdateDomainRecord",
                {"RecordId": record["RecordId"], "RR": rr, "Type": record_type, "Value": ip, "TTL": 600},
            )
            if "RecordId" in update:
                return UpdateResult(True, f"已更新为 {ip}", ip)
            return UpdateResult(False, update.get("Message", "更新记录失败"))
        except Exception as exc:
            return UpdateResult(False, str(exc))
