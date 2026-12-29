"""Public IP detection with domestic-first sources."""

import ipaddress
import re
import time

import requests

_IPV4_RE = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|[01]?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d?\d)\b")

_DOMESTIC_SOURCES = {"ipip.net", "3322.net", "3322-dyndns", "oray"}

_IP_SOURCES: list[tuple[str, str]] = [
    ("ipip.net", "https://myip.ipip.net"),
    ("3322.net", "http://ip.3322.net"),
    ("3322-dyndns", "http://members.3322.org/dyndns/getip"),
    ("oray", "https://ddns.oray.com/checkip"),
    ("ip.sb-ipv4", "https://api-ipv4.ip.sb/ip"),
    ("icanhazip-ipv4", "https://ipv4.icanhazip.com"),
    ("ipify-ipv4", "https://api-ipv4.ipify.org"),
]

_IPV6_SOURCES: list[tuple[str, str]] = [
    ("ip.sb-ipv6", "https://api-ipv6.ip.sb/ip"),
    ("icanhazip-ipv6", "https://ipv6.icanhazip.com"),
    ("ipify-ipv6", "https://api64.ipify.org"),
]

_CACHE_TTL = 60.0
_cached_ip: str | None = None
_cached_time: float = 0.0
_cached_ipv6: str | None = None
_cached_ipv6_time: float = 0.0


def _extract_ipv4(text: str) -> str | None:
    match = _IPV4_RE.search(text.strip())
    return match.group(0) if match else None


def _extract_ipv6(text: str) -> str | None:
    candidate = text.strip().split()[0] if text.strip() else ""
    try:
        addr = ipaddress.IPv6Address(candidate)
        return str(addr)
    except ValueError:
        return None


def _fetch_ip(
    session: requests.Session,
    name: str,
    url: str,
    extractor,
) -> str | None:
    try:
        response = session.get(url, timeout=10)
        response.raise_for_status()
        return extractor(response.text)
    except Exception:
        return None


def _domestic_score(sources: list[str]) -> int:
    return sum(3 for source in sources if source in _DOMESTIC_SOURCES)


def _domestic_count(sources: list[str]) -> int:
    return sum(1 for source in sources if source in _DOMESTIC_SOURCES)


def clear_ip_cache() -> None:
    global _cached_ip, _cached_time, _cached_ipv6, _cached_ipv6_time
    _cached_ip = None
    _cached_time = 0.0
    _cached_ipv6 = None
    _cached_ipv6_time = 0.0


def get_public_ip(*, force: bool = False) -> str:
    global _cached_ip, _cached_time

    now = time.time()
    if not force and _cached_ip and (now - _cached_time) < _CACHE_TTL:
        return _cached_ip

    session = requests.Session()
    session.trust_env = False
    session.headers.update({"User-Agent": "DynamicDDNS/1.0"})

    seen: dict[str, list[str]] = {}
    last_error = ""

    for name, url in _IP_SOURCES:
        ip = _fetch_ip(session, name, url, _extract_ipv4)
        if not ip:
            last_error = f"{name} 无有效响应"
            continue
        seen.setdefault(ip, []).append(name)

        domestic_count = _domestic_count(seen[ip])
        if domestic_count >= 2:
            break

    if not seen:
        raise RuntimeError(f"无法获取公网 IP: {last_error or '所有检测源均失败'}")

    best_ip = max(seen.items(), key=lambda item: (len(item[1]), _domestic_score(item[1])))[0]

    _cached_ip = best_ip
    _cached_time = now
    return best_ip


def get_public_ipv6(*, force: bool = False) -> str:
    global _cached_ipv6, _cached_ipv6_time

    now = time.time()
    if not force and _cached_ipv6 and (now - _cached_ipv6_time) < _CACHE_TTL:
        return _cached_ipv6

    session = requests.Session()
    session.trust_env = False
    session.headers.update({"User-Agent": "DynamicDDNS/1.0"})

    last_error = ""
    for name, url in _IPV6_SOURCES:
        ip = _fetch_ip(session, name, url, _extract_ipv6)
        if ip:
            _cached_ipv6 = ip
            _cached_ipv6_time = now
            return ip
        last_error = f"{name} 无有效响应"

    raise RuntimeError(f"无法获取公网 IPv6: {last_error or '所有检测源均失败'}")


def get_public_ip_by_record_type(record_type: str = "A", *, force: bool = False) -> str:
    if (record_type or "A").strip().upper() == "AAAA":
        return get_public_ipv6(force=force)
    return get_public_ip(force=force)
