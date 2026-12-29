"""DDNS provider base class."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from src.core.models import FieldDef


@dataclass
class UpdateResult:
    success: bool
    message: str
    ip: str | None = None


class BaseProvider(ABC):
    name: str = "Base"
    display_name: str = "Base Provider"
    description: str = ""
    setup_guide: str = ""

    @classmethod
    @abstractmethod
    def fields(cls) -> list[FieldDef]:
        ...

    @classmethod
    @abstractmethod
    def validate_config(cls, config: dict[str, str]) -> tuple[bool, str]:
        ...

    @classmethod
    @abstractmethod
    def update(cls, config: dict[str, str], ip: str) -> UpdateResult:
        ...

    @classmethod
    def get_public_ip(cls, config: dict[str, str] | None = None) -> str:
        from src.core.ip_detector import get_public_ip_by_record_type

        record_type = ((config or {}).get("record_type") or "A").strip().upper()
        return get_public_ip_by_record_type(record_type)
