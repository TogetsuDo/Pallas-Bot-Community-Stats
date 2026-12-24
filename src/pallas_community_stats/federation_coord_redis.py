"""协调 Redis 聚合。保留旧 claim 指标，另计当前 TTL peer 名册。"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable

_SCAN_KEY_LIMIT = 8000
_SCAN_DEADLINE_SEC = 3.0
_CACHE_TTL_SEC = 60.0

_coord_active_cache: dict[str, tuple[int | None, float]] = {}
_coord_roster_cache: dict[str, tuple[int | None, float]] = {}
_active_scan_lock = threading.Lock()
_roster_scan_lock = threading.Lock()


def clear_coord_active_cache() -> None:
    _coord_active_cache.clear()
    _coord_roster_cache.clear()


def cached_count(
    redis_url: str,
    key_prefix: str,
    cache: dict[str, tuple[int | None, float]],
    lock: threading.Lock,
    scan: Callable[[str, str], int | None],
) -> int | None:
    raw_url = (redis_url or "").strip()
    prefix = (key_prefix or "").strip().rstrip(":")
    if not raw_url or not prefix:
        return None
    cache_key = f"{raw_url}\0{prefix}"
    now = time.monotonic()
    hit = cache.get(cache_key)
    if hit is not None and now < hit[1]:
        return hit[0]
    # One refresh per metric; concurrent requests do not queue Redis scans.
    if not lock.acquire(blocking=False):
        return None
    try:
        hit = cache.get(cache_key)
        if hit is not None and time.monotonic() < hit[1]:
            return hit[0]
        value = scan(raw_url, prefix)
        cache[cache_key] = (value, time.monotonic() + _CACHE_TTL_SEC)
        return value
    finally:
        lock.release()


def count_coord_active_deployments(redis_url: str, key_prefix: str) -> int | None:
    return cached_count(redis_url, key_prefix, _coord_active_cache, _active_scan_lock, scan_coord_active_deployments)


def count_coord_roster_deployments(redis_url: str, key_prefix: str) -> int | None:
    return cached_count(redis_url, key_prefix, _coord_roster_cache, _roster_scan_lock, scan_coord_roster_deployments)


def scan_deployments(raw_url: str, prefix: str, *, roster: bool) -> int | None:
    try:
        import redis
    except ImportError:
        return None
    segment = "peer_bots" if roster else "ingress"
    pattern = f"{prefix}:{segment}:*"
    try:
        client = redis.Redis.from_url(
            raw_url,
            socket_connect_timeout=1.0,
            socket_timeout=1.0,
            decode_responses=True,
        )
        try:
            owners: set[str] = set()
            scanned = 0
            deadline = time.monotonic() + _SCAN_DEADLINE_SEC
            for key in client.scan_iter(match=pattern, count=200):
                if time.monotonic() >= deadline or scanned >= _SCAN_KEY_LIMIT:
                    return None  # An incomplete scan is not an exact count.
                scanned += 1
                value = client.get(key)
                if time.monotonic() >= deadline:
                    return None
                if not value:
                    continue  # TTL expired since SCAN.
                if roster:
                    try:
                        data = json.loads(value)
                    except (ValueError, TypeError):
                        continue
                    if not isinstance(data, dict):
                        continue
                    owner = str(data.get("deployment_id") or "").strip().lower()
                    if owner != str(key).rsplit(":", 1)[-1].strip().lower():
                        continue
                else:
                    owner = str(value).strip().lower()
                if owner:
                    owners.add(owner)
            if time.monotonic() >= deadline:
                return None
            return len(owners)
        finally:
            client.close()
    except Exception:
        return None


def scan_coord_active_deployments(raw_url: str, prefix: str) -> int | None:
    return scan_deployments(raw_url, prefix, roster=False)


def scan_coord_roster_deployments(raw_url: str, prefix: str) -> int | None:
    return scan_deployments(raw_url, prefix, roster=True)
