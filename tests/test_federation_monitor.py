import uuid

import pytest
from fastapi.testclient import TestClient

from pallas_community_stats.app import create_app
from pallas_community_stats.config import Settings


@pytest.fixture
def fed_client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = Settings(
        db_path=tmp_path / "fed.db",
        heartbeat_token="hb",
        bootstrap_enabled=True,
        instance_secret="pool-secret",
        federate_id="test-pool",
        federate_coord_redis_url="redis://127.0.0.1:6399/2",
    )
    return TestClient(create_app(settings))


def test_bootstrap_records_member_and_overview(fed_client: TestClient) -> None:
    dep = str(uuid.uuid4())
    headers = {
        "Authorization": "Bearer pool-secret",
        "X-Deployment-Id": dep,
    }
    boot = fed_client.get("/v1/bootstrap", headers=headers)
    assert boot.status_code == 200

    overview = fed_client.get("/v1/monitor/overview").json()
    assert overview["federation"]["members_total"] == 1
    assert overview["federation"]["members_online"] == 0

    fed_client.post(
        "/v1/heartbeat",
        json={"deployment_id": dep, "online_bots": 1},
        headers={"Authorization": "Bearer hb"},
    )
    overview2 = fed_client.get("/v1/monitor/overview").json()
    assert overview2["federation"]["members_online"] == 1

    onboarding = fed_client.get("/v1/federation/onboarding").json()
    assert onboarding["pool_stats"]["members_total"] == 1
    assert onboarding["pool_stats"]["members_online"] == 1


def test_monitor_reports_roster_count_not_community_heartbeat(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("pallas_community_stats.federation_monitor.count_coord_roster_deployments", lambda *_: 2)
    monkeypatch.setattr("pallas_community_stats.federation_monitor.count_coord_active_deployments", lambda *_: None)
    settings = Settings(
        db_path=tmp_path / "fed.db",
        bootstrap_enabled=True,
        instance_secret="test",
        federate_id="test-pool",
        federate_coord_redis_url="redis://test.invalid/2",
    )
    client = TestClient(create_app(settings))
    overview = client.get("/v1/monitor/overview").json()["federation"]
    assert overview["coord_roster_deployments"] == 2
    assert overview["coord_active_deployments"] is None
    assert overview["members_online"] == 0
    assert client.get("/v1/federation/onboarding").json()["pool_stats"]["coord_roster_deployments"] == 2


def test_monitor_counts_only_configured_pool(tmp_path, monkeypatch) -> None:
    import time

    from pallas_community_stats.db import StatsStore

    monkeypatch.chdir(tmp_path)
    store = StatsStore(tmp_path / "fed.db")
    for pool in ("test-pool", "old-pool"):
        store.record_federation_bootstrap(deployment_id=str(uuid.uuid4()), federate_id=pool, seen_unix=int(time.time()))
    assert store.aggregate_federation_monitor(online_ttl_sec=900, federate_id="test-pool")["members_total"] == 1
    assert store.aggregate_federation_monitor(online_ttl_sec=900)["members_total"] == 2
