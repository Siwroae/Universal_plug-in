"""DDNS provider registry."""

from .aliyun import AliyunProvider
from .baidu import BaiduCloudProvider
from .base import BaseProvider, UpdateResult
from .cloudflare import CloudflareProvider
from .custom_http import CustomHTTPProvider
from .huawei import HuaweiProvider
from .jdcloud import JDCloudProvider
from .tencent import TencentProvider

PROVIDERS: dict[str, type[BaseProvider]] = {
    AliyunProvider.name: AliyunProvider,
    BaiduCloudProvider.name: BaiduCloudProvider,
    CloudflareProvider.name: CloudflareProvider,
    CustomHTTPProvider.name: CustomHTTPProvider,
    HuaweiProvider.name: HuaweiProvider,
    JDCloudProvider.name: JDCloudProvider,
    TencentProvider.name: TencentProvider,
}

PROVIDER_LIST: list[type[BaseProvider]] = [
    AliyunProvider,
    BaiduCloudProvider,
    TencentProvider,
    HuaweiProvider,
    JDCloudProvider,
    CloudflareProvider,
    CustomHTTPProvider,
]

__all__ = [
    "AliyunProvider",
    "BaiduCloudProvider",
    "BaseProvider",
    "CloudflareProvider",
    "CustomHTTPProvider",
    "HuaweiProvider",
    "JDCloudProvider",
    "PROVIDER_LIST",
    "PROVIDERS",
    "TencentProvider",
    "UpdateResult",
    "get_provider",
]


def get_provider(name: str) -> type[BaseProvider] | None:
    return PROVIDERS.get(name)
