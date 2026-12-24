from unittest.mock import patch

from pallas_community_stats.federation_coord_redis import (
    clear_coord_active_cache,
    count_coord_active_deployments,
)


def test_coord_active_cache_reuses_scan_result() -> None:
    clear_coord_active_cache()
    calls = {"n": 0}

    def fake_scan(raw_url: str, prefix: str) -> int:
        calls["n"] += 1
        assert raw_url == "redis://127.0.0.1:6399/2"
        assert prefix == "pallas:fed:test"
        return 4

    with patch(
        "pallas_community_stats.federation_coord_redis.scan_coord_active_deployments",
        side_effect=fake_scan,
    ):
        url = "redis://127.0.0.1:6399/2"
        prefix = "pallas:fed:test"
        assert count_coord_active_deployments(url, prefix) == 4
        assert count_coord_active_deployments(url, prefix) == 4
        assert calls["n"] == 1

    clear_coord_active_cache()


def test_roster_count_separates_valid_live_members_from_claims(monkeypatch) -> None:
    from unittest.mock import Mock

    from pallas_community_stats import federation_coord_redis as mod

    client = Mock()
    prefix = "pallas:fed:test"
    roster_key = f"{prefix}:peer_bots:dep-one"
    bad_key = f"{prefix}:peer_bots:bad"
    expired_key = f"{prefix}:peer_bots:expired"
    claim_key = f"{prefix}:ingress:example:1:1"
    client.scan_iter.side_effect = lambda *, match, count: (
        [roster_key, roster_key, bad_key, expired_key] if ":peer_bots:" in match else [claim_key]
    )
    client.get.side_effect = {
        roster_key: '{"deployment_id":"dep-one","online_bot_ids":[123]}',
        bad_key: '{"deployment_id":"another-deployment"}',
        expired_key: None,
        claim_key: "old-dep",
    }.get
    monkeypatch.setattr("redis.Redis.from_url", lambda *_args, **_kwargs: client)
    assert mod.scan_coord_roster_deployments("redis://test.invalid/2", prefix) == 1
    assert mod.scan_coord_active_deployments("redis://test.invalid/2", prefix) == 1
    monkeypatch.setattr(mod, "_SCAN_KEY_LIMIT", 1)
    assert mod.scan_coord_roster_deployments("redis://test.invalid/2", prefix) is None
    assert client.close.call_count == 3


def test_concurrent_coord_scan_does_not_launch_duplicate_redis_work(monkeypatch) -> None:
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from pallas_community_stats import federation_coord_redis as mod

    clear_coord_active_cache()
    started = threading.Event()
    release = threading.Event()
    calls = 0

    def slow_scan(*_args):
        nonlocal calls
        calls += 1
        started.set()
        assert release.wait(timeout=2)
        return 3

    monkeypatch.setattr(mod, "scan_coord_roster_deployments", slow_scan)
    with ThreadPoolExecutor(max_workers=2) as executor:
        active = executor.submit(mod.count_coord_roster_deployments, "redis://test.invalid", "test")
        try:
            assert started.wait(timeout=1)
            assert mod.count_coord_roster_deployments("redis://test.invalid", "test") is None
        finally:
            release.set()
        assert active.result() == 3
    assert mod.count_coord_roster_deployments("redis://test.invalid", "test") == 3
    assert calls == 1
    clear_coord_active_cache()
