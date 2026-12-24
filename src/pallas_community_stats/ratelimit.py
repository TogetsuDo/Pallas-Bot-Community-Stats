"""进程内限流：token 未配置时的开放写入防护。"""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from functools import lru_cache
from ipaddress import ip_address, ip_network

_lock = threading.Lock()
_ip_hits: dict[str, list[float]] = defaultdict(list)
_deployment_last: dict[str, float] = {}
_last_prune = 0.0
_MAX_TRACKED_KEYS = 100_000


@lru_cache(maxsize=32)
def trusted_proxy_networks(raw: str):
    networks = []
    for block in raw.split(","):
        try:
            networks.append(ip_network(block.strip(), strict=False))
        except ValueError:
            continue
    return tuple(networks)


def normalized_ip(raw: str):
    try:
        parsed = ip_address(raw)
        return getattr(parsed, "ipv4_mapped", None) or parsed
    except ValueError:
        return None


def client_ip(request) -> str:
    peer = normalized_ip(request.client.host) if request.client else None
    if peer is None:
        return "unknown"
    settings = request.app.state.settings
    trusted = trusted_proxy_networks(settings.trusted_proxy_cidrs)

    def is_trusted(address) -> bool:
        return any(address in network for network in trusted)

    if not is_trusted(peer):
        return str(peer)
    raw = ",".join(request.headers.getlist("x-forwarded-for"))
    # Never accept a caller's leftmost value blindly. Only walk a bounded,
    # trusted proxy chain from the actual socket peer towards the client.
    if not raw or len(raw) > 4096:
        return str(peer)
    chain = raw.split(",")
    if len(chain) > 32:
        return str(peer)
    for part in reversed(chain):
        address = normalized_ip(part.strip())
        if address is None:
            return str(peer)
        if not is_trusted(address):
            return str(address)
    return str(peer)


def check_heartbeat_rate_limit(
    *,
    client_host: str,
    deployment_id: str,
    per_ip_per_min: int,
    min_interval_per_deployment_sec: float,
) -> None:
    if per_ip_per_min <= 0 and min_interval_per_deployment_sec <= 0:
        return
    from pallas_community_stats.redis_ratelimit import check_heartbeat_rate_limit_redis

    if check_heartbeat_rate_limit_redis(
        client_host=client_host,
        deployment_id=deployment_id,
        per_ip_per_min=per_ip_per_min,
        min_interval_per_deployment_sec=min_interval_per_deployment_sec,
    ):
        return
    global _last_prune
    now = time.time()
    with _lock:
        if now - _last_prune >= 60:
            for key, hits in list(_ip_hits.items()):
                if not hits or hits[-1] <= now - 60:
                    _ip_hits.pop(key, None)
            for key, seen in list(_deployment_last.items()):
                if now - seen >= max(60, min_interval_per_deployment_sec):
                    _deployment_last.pop(key, None)
            _last_prune = now
        if min_interval_per_deployment_sec > 0:
            last = _deployment_last.get(deployment_id)
            if last is not None and now - last < min_interval_per_deployment_sec:
                raise RateLimitExceeded("deployment heartbeat too frequent")
            if deployment_id not in _deployment_last and len(_deployment_last) >= _MAX_TRACKED_KEYS:
                raise RateLimitExceeded("deployment rate limit capacity reached")
        if per_ip_per_min > 0:
            window_start = now - 60.0
            if client_host not in _ip_hits and len(_ip_hits) >= _MAX_TRACKED_KEYS:
                raise RateLimitExceeded("ip rate limit capacity reached")
            hits = [t for t in _ip_hits.get(client_host, ()) if t >= window_start]
            if len(hits) >= per_ip_per_min:
                raise RateLimitExceeded("ip rate limit exceeded")
            hits.append(now)
            _ip_hits[client_host] = hits
        if min_interval_per_deployment_sec > 0:
            _deployment_last[deployment_id] = now


def clear_rate_limit_state_for_tests() -> None:
    global _last_prune
    with _lock:
        _ip_hits.clear()
        _deployment_last.clear()
        _last_prune = 0.0


class RateLimitExceeded(Exception):
    pass
