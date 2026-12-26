import uuid
from concurrent.futures import ThreadPoolExecutor
from time import time

import pytest
from fastapi.testclient import TestClient

from pallas_community_stats.app import create_app
from pallas_community_stats.config import Settings
from pallas_community_stats.corpus_store import CorpusStore


def test_snapshot_order_across_connections_and_empty_board(tmp_path):
    path = tmp_path / "fleet.db"
    stores = [CorpusStore(path), CorpusStore(path)]
    now = int(time())

    def send(offset):
        return stores[offset % 2].upsert_hot_snapshot(
            deployment_id="demo", as_of_unix=now + offset, items=[{"keywords": "热词", "score": 10 + offset}]
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(send, [0, -1]))
    assert send(-2) is False
    assert send(3600) is False
    assert stores[0].aggregate_hot_keywords_fleet()[0]["score"] == 10
    assert stores[1].upsert_hot_snapshot(deployment_id="demo", as_of_unix=now + 1, items=[])
    assert send(1)
    assert send(0) is False
    assert stores[0].aggregate_hot_keywords_fleet() == []


@pytest.fixture
def fleet_client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = Settings(
        db_path=tmp_path / "fleet.db",
        heartbeat_token="",
        corpus_default_contribute=True,
        corpus_public_api_base="https://stats.example/v1/corpus",
    )
    return TestClient(create_app(settings))


def test_heartbeat_hot_snapshot_and_fleet_mode(fleet_client: TestClient, monkeypatch) -> None:
    now = 1_800_000_000
    monkeypatch.setattr("pallas_community_stats.corpus_store.time.time", lambda: now)
    dep = str(uuid.uuid4())
    response = fleet_client.post(
        "/v1/heartbeat",
        json={
            "deployment_id": dep,
            "corpus_hot_snapshot": {
                "as_of": now - 100,
                "items": [
                    {"keywords": "你好", "score": 12},
                    {"keywords": "晚安", "score": 8},
                ],
            },
        },
    )
    assert response.json()["snapshot_accepted"] is True
    hot = fleet_client.get("/v1/corpus/hot", params={"mode": "fleet", "limit": 10})
    assert hot.status_code == 200
    body = hot.json()
    assert body["mode"] == "fleet"
    keywords = [item["keywords"] for item in body["items"]]
    assert "你好" in keywords
    assert body["items"][0]["answers"] == []
