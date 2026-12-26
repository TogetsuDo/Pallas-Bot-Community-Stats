import os
import random
import runpy
import sqlite3
import stat
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pallas_community_stats.app import create_app
from pallas_community_stats.config import Settings
from pallas_community_stats.corpus_store import HOT_CORPUS_PERIOD_SEC, CorpusStore
from pallas_community_stats.hot_snapshot import (
    HOT_SNAPSHOT_FILENAME,
    HOT_SNAPSHOT_MAX_BYTES,
    HOT_SNAPSHOT_MAX_CANDIDATES,
    HotSnapshotError,
    build_hot_snapshot,
    build_hot_snapshot_from_database,
    read_hot_snapshot,
    select_hot_snapshot_items,
    write_hot_snapshot,
)


def make_snapshot(as_of: int, score: int = 7) -> dict:
    item = {
        "keywords": "热词",
        "score": score,
        "answers": [{"answer_keywords": "答案", "message": "代表回复", "count": score}],
    }
    return {
        "schema_version": 1,
        "as_of_unix": as_of,
        "pool": [item],
        "recent": {period: [item] for period in HOT_CORPUS_PERIOD_SEC},
    }


def test_background_refresh_matches_sql_through_changes_and_expiry(tmp_path, monkeypatch):
    from pallas_community_stats import hot_refresh

    db = tmp_path / "stats.db"
    store = CorpusStore(db)
    now = int(time.time())
    output = tmp_path / HOT_SNAPSHOT_FILENAME

    def check(at):
        hot_refresh.refresh(db, as_of=at)
        assert read_hot_snapshot(output, now_unix=at) == build_hot_snapshot_from_database(db, as_of_unix=at)

    with store._connect() as conn:
        for i in range(400):
            key = f"k{i}"
            conn.execute("INSERT INTO corpus_contexts(keywords_hash,keywords,time) VALUES (?,?,?)", (key, key, now))
            conn.execute("INSERT INTO corpus_answers VALUES (?, 'a',0,2,?,'[]')", (key, now - i))
    store.insert_context(keywords="更新", context_time=now, answers=[{"keywords": "答", "time": now, "count": 23}])
    check(now)
    store.insert_context(keywords="更新", context_time=now, answers=[{"keywords": "答", "time": now, "count": 3}])
    with store._connect() as conn:
        conn.execute("DELETE FROM corpus_answers WHERE keywords_hash='k2'")
        conn.execute("UPDATE corpus_answers SET group_id=7 WHERE keywords_hash='k3'")
    check(now + 86400)
    check(now + 86401)
    check(now + 604801)
    check(now + 2592001)
    previous = output.read_bytes()
    monkeypatch.setattr(hot_refresh, "write_hot_snapshot", lambda *_: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        hot_refresh.refresh(db, as_of=now + 2592002)
    assert output.read_bytes() == previous


def test_dirty_ack_preserves_concurrent_changes(tmp_path, monkeypatch):
    from pallas_community_stats import hot_refresh

    db = tmp_path / "race.db"
    store = CorpusStore(db)
    now = int(time.time())

    def contribute(n):
        store.insert_context(keywords="词", context_time=now, answers=[{"keywords": "答", "time": now, "count": n}])

    hot_refresh.refresh(db, as_of=now)
    contribute(1)
    update = hot_refresh.update_scores

    def race(*args):
        update(*args)
        contribute(7)

    with monkeypatch.context() as patch:
        patch.setattr(hot_refresh, "update_scores", race)
        hot_refresh.refresh(db, as_of=now)
    monkeypatch.setattr(hot_refresh, "seed_scores", lambda *_: pytest.fail("unexpected full scan"))
    hot_refresh.refresh(db, as_of=now)
    assert read_hot_snapshot(tmp_path / HOT_SNAPSHOT_FILENAME)["pool"][0]["score"] == 7


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.chdir(tmp_path)
    return TestClient(create_app(Settings(db_path=tmp_path / "stats.db")))


def test_snapshot_candidates_match_original_sql_for_all_modes(tmp_path, monkeypatch) -> None:
    now = 2_000_000_000
    monkeypatch.setattr("pallas_community_stats.corpus_store.time.time", lambda: now)
    db_path = tmp_path / "stats.db"
    store = CorpusStore(db_path)
    with store._connect() as conn:
        contexts = [(f"k{i:03}", f"词{i:03}", now) for i in range(30)]
        conn.executemany("INSERT INTO corpus_contexts (keywords_hash, keywords, time) VALUES (?, ?, ?)", contexts)
        answers = []
        for i in range(30):
            count = 100 - i
            answers.append((f"k{i:03}", "回答", 0, count, now, '["[CQ:face,id=1]", "正文"]'))
            if i == 0:
                answers.extend(
                    [
                        ("k000", "较低回复", 0, 5, now - 1, '["较低"]'),
                        ("k000", "群内回复", 123, 10000, now, '["不共享"]'),
                    ]
                )
        conn.executemany(
            """
            INSERT INTO corpus_answers (
                keywords_hash, answer_keywords, group_id, count, time, messages_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            answers,
        )
        # A high-ranked row without a visible answer remains a candidate and consumes the old SQL LIMIT.
        conn.execute(
            "INSERT INTO corpus_contexts (keywords_hash, keywords, time) VALUES ('hidden', '[CQ:face,id=2]', ?)",
            (now,),
        )
        conn.execute(
            "INSERT INTO corpus_answers (keywords_hash, answer_keywords, group_id, count, time, messages_json) "
            "VALUES ('hidden', 'hidden answer', 0, 200, ?, '[\"[CQ:image,id=x]\"]')",
            (now,),
        )

    with sqlite3.connect(db_path) as conn:
        schema_before = conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name").fetchall()
    snapshot = build_hot_snapshot_from_database(db_path, as_of_unix=now)
    output = tmp_path / HOT_SNAPSHOT_FILENAME
    write_hot_snapshot(output, snapshot)
    loaded = read_hot_snapshot(output, now_unix=now)

    assert loaded["as_of_unix"] == now
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name").fetchall() == schema_before
    for mode, period in [("pool", "day"), *(("recent", p) for p in HOT_CORPUS_PERIOD_SEC)]:
        for limit in (5, 10, 80):
            expected = store.aggregate_hot_keywords(mode=mode, period=period, limit=limit)
            actual = select_hot_snapshot_items(loaded, mode=mode, period=period, limit=limit)
            assert actual == expected


def test_builder_reads_original_database_only_and_does_not_create_a_copy(tmp_path, monkeypatch) -> None:
    db_path = tmp_path / "stats.db"
    CorpusStore(db_path)
    original_connect = sqlite3.connect
    connections = []

    def track_connect(database, *args, **kwargs):
        connection = original_connect(database, *args, **kwargs)
        connections.append((database, kwargs, connection))
        return connection

    monkeypatch.setattr("pallas_community_stats.hot_snapshot.sqlite3.connect", track_connect)
    monkeypatch.setattr(
        "pallas_community_stats.hot_snapshot.tempfile.TemporaryDirectory",
        lambda **_kwargs: pytest.fail("builder created a temporary database copy"),
    )
    before = db_path.read_bytes()
    before_mtime = db_path.stat().st_mtime_ns
    entries_before = sorted(path.name for path in tmp_path.iterdir())

    build_hot_snapshot_from_database(db_path, as_of_unix=int(time.time()))

    assert len(connections) == 1
    uri, kwargs, connection = connections[0]
    assert uri == f"{db_path.resolve().as_uri()}?mode=ro"
    assert kwargs["uri"] is True
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        connection.execute("CREATE TABLE prohibited (value TEXT)")
    connection.close()
    assert db_path.read_bytes() == before
    assert db_path.stat().st_mtime_ns == before_mtime
    assert sorted(path.name for path in tmp_path.iterdir()) == entries_before


def test_cli_builds_snapshot_from_original_database(tmp_path, monkeypatch) -> None:
    db_path = tmp_path / "stats.db"
    CorpusStore(db_path)
    output = tmp_path / HOT_SNAPSHOT_FILENAME
    now = int(time.time())
    before = db_path.read_bytes()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "build_corpus_hot_snapshot.py",
            "--db",
            str(db_path),
            "--as-of-unix",
            str(now),
            "--output",
            str(output),
        ],
    )

    with pytest.raises(SystemExit) as exit_info:
        runpy.run_path(
            str(Path(__file__).resolve().parents[1] / "scripts/build_corpus_hot_snapshot.py"), run_name="__main__"
        )

    assert exit_info.value.code == 0
    assert read_hot_snapshot(output, now_unix=now)["as_of_unix"] == now
    assert db_path.read_bytes() == before
    assert sorted(path.name for path in tmp_path.iterdir()) == [HOT_SNAPSHOT_FILENAME, "stats.db"]


def test_cli_refuses_to_replace_the_database(tmp_path, monkeypatch) -> None:
    db_path = tmp_path / "stats.db"
    CorpusStore(db_path)
    before = db_path.read_bytes()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "build_corpus_hot_snapshot.py",
            "--db",
            str(db_path),
            "--as-of-unix",
            str(int(time.time())),
            "--output",
            str(db_path),
        ],
    )

    with pytest.raises(SystemExit) as exit_info:
        runpy.run_path(
            str(Path(__file__).resolve().parents[1] / "scripts/build_corpus_hot_snapshot.py"), run_name="__main__"
        )

    assert exit_info.value.code == 2
    assert db_path.read_bytes() == before


@pytest.mark.parametrize("mode,period", [("pool", "day"), ("recent", "day"), ("recent", "month")])
def test_route_serves_snapshot_as_of_without_hot_database_query(client, tmp_path, mode, period) -> None:
    now = int(time.time())
    path = tmp_path / HOT_SNAPSHOT_FILENAME
    write_hot_snapshot(path, make_snapshot(now))
    client.app.state.corpus_store.aggregate_hot_keywords = lambda **_kwargs: pytest.fail("hot DB query used")

    response = client.get("/v1/corpus/hot", params={"mode": mode, "period": period, "limit": 10})

    assert response.status_code == 200
    assert response.json()["as_of"].endswith("Z")
    assert response.json()["items"][0]["keywords"] == "热词"
    assert response.json()["items"][0]["answers"][0]["message"] == "代表回复"
    assert response.headers["cache-control"].startswith("public, max-age=")


@pytest.mark.parametrize("contents", [None, b"{", b'{"schema_version":true}', b"x" * (HOT_SNAPSHOT_MAX_BYTES + 1)])
def test_missing_or_invalid_snapshot_fails_closed(client, tmp_path, contents) -> None:
    path = tmp_path / HOT_SNAPSHOT_FILENAME
    if contents is not None:
        path.write_bytes(contents)

    response = client.get("/v1/corpus/hot", params={"mode": "pool", "limit": 10})

    assert response.status_code == 503
    assert response.headers["retry-after"] == "300"
    assert response.headers["cache-control"] == "no-store"


def test_snapshot_route_does_not_change_corpus_schema(client, tmp_path) -> None:
    db_path = tmp_path / "stats.db"
    with sqlite3.connect(db_path) as conn:
        before = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'corpus_%'").fetchall()

    response = client.get("/v1/corpus/hot", params={"mode": "pool"})

    with sqlite3.connect(db_path) as conn:
        after = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'corpus_%'").fetchall()
    assert response.status_code == 503
    assert after == before


def test_old_snapshot_remains_available_and_read_does_not_cache(client, tmp_path) -> None:
    now = int(time.time())
    path = tmp_path / HOT_SNAPSHOT_FILENAME
    write_hot_snapshot(path, make_snapshot(now - 86401))
    assert client.get("/v1/corpus/hot", params={"mode": "recent"}).status_code == 200

    write_hot_snapshot(path, make_snapshot(now))
    loaded = read_hot_snapshot(path, now_unix=now)
    loaded["pool"][0]["score"] = -999
    assert read_hot_snapshot(path, now_unix=now)["pool"][0]["score"] == 7


def test_atomic_concurrent_replacements_never_expose_partial_json(tmp_path) -> None:
    path = tmp_path / HOT_SNAPSHOT_FILENAME
    now = int(time.time())
    snapshots = [make_snapshot(now, score) for score in (11, 22)]
    write_hot_snapshot(path, snapshots[0])

    def replace(snapshot: dict) -> None:
        for _ in range(20):
            write_hot_snapshot(path, snapshot)

    with ThreadPoolExecutor(max_workers=3) as executor:
        writers = [executor.submit(replace, snapshot) for snapshot in snapshots]
        for _ in range(40):
            score = read_hot_snapshot(path, now_unix=now)["pool"][0]["score"]
            assert score in {11, 22}
        for writer in writers:
            writer.result()

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert list(tmp_path.glob(f".{HOT_SNAPSHOT_FILENAME}.*.tmp")) == []


def test_snapshot_reader_rejects_symlinks_and_duplicate_json_keys(tmp_path) -> None:
    target = tmp_path / "target.json"
    link = tmp_path / HOT_SNAPSHOT_FILENAME
    now = int(time.time())
    write_hot_snapshot(target, make_snapshot(now))
    link.symlink_to(target)
    with pytest.raises(HotSnapshotError):
        read_hot_snapshot(link, now_unix=now)

    link.unlink()
    link.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
    with pytest.raises(HotSnapshotError, match="malformed"):
        read_hot_snapshot(link, now_unix=now)


def test_snapshot_output_keeps_original_when_new_snapshot_exceeds_limit(tmp_path) -> None:
    path = tmp_path / HOT_SNAPSHOT_FILENAME
    now = int(time.time())
    original = make_snapshot(now, 3)
    write_hot_snapshot(path, original)
    oversized = make_snapshot(now, 4)
    oversized["pool"][0]["keywords"] = "x" * (HOT_SNAPSHOT_MAX_BYTES + 1)

    with pytest.raises(HotSnapshotError):
        write_hot_snapshot(path, oversized)
    assert read_hot_snapshot(path, now_unix=now)["pool"][0]["score"] == 3


def test_default_fleet_mode_keeps_existing_database_behavior(client) -> None:
    calls = []
    client.app.state.corpus_store.aggregate_hot_keywords = lambda **kwargs: calls.append(kwargs) or []

    response = client.get("/v1/corpus/hot", params={"limit": 10})

    assert response.status_code == 200
    assert calls == [{"mode": "fleet", "period": "day", "limit": 10}]


def test_builder_rejects_unknown_database_without_changing_its_schema(tmp_path) -> None:
    db_path = tmp_path / "empty.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE unrelated (value TEXT)")
    before = (
        sqlite3.connect(db_path).execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name").fetchall()
    )

    with pytest.raises(HotSnapshotError, match="corpus tables"):
        build_hot_snapshot_from_database(db_path, as_of_unix=int(time.time()))

    after = sqlite3.connect(db_path).execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name").fetchall()
    assert after == before


def test_builder_rejects_missing_and_non_sqlite_databases(tmp_path) -> None:
    missing = tmp_path / "missing.db"
    with pytest.raises(HotSnapshotError, match="does not exist"):
        build_hot_snapshot_from_database(missing, as_of_unix=int(time.time()))
    assert not missing.exists()

    invalid = tmp_path / "invalid.db"
    invalid.write_bytes(b"not a SQLite database")
    before = invalid.read_bytes()
    with pytest.raises(HotSnapshotError, match="read-only mode"):
        build_hot_snapshot_from_database(invalid, as_of_unix=int(time.time()))
    assert invalid.read_bytes() == before


def test_builder_rejects_nonpositive_as_of(tmp_path) -> None:
    db_path = tmp_path / "stats.db"
    CorpusStore(db_path)
    before = db_path.read_bytes()

    with pytest.raises(HotSnapshotError, match="timestamp"):
        build_hot_snapshot_from_database(db_path, as_of_unix=0)

    assert db_path.read_bytes() == before


def test_single_bounded_candidate_aggregation_matches_old_queries_for_random_data(tmp_path, monkeypatch) -> None:
    now = 2_000_000_000
    monkeypatch.setattr("pallas_community_stats.corpus_store.time.time", lambda: now)
    db_path = tmp_path / "stats.db"
    store = CorpusStore(db_path)
    rng = random.Random(1947)
    time_choices = [
        now,
        *(now - seconds for seconds in HOT_CORPUS_PERIOD_SEC.values()),
        *(now - seconds - 1 for seconds in HOT_CORPUS_PERIOD_SEC.values()),
    ]
    with store._connect() as conn:
        for index in range(400):
            keywords = f"[CQ:face,id={index}]" if index < 245 else f"词{index:03}"
            keywords_hash = f"random-{index:03}"
            conn.execute(
                "INSERT INTO corpus_contexts (keywords_hash, keywords, time) VALUES (?, ?, ?)",
                (keywords_hash, keywords, now),
            )
            base_count = 5000 - index if index < 245 else rng.choice((-10, -3, 0, 1, 5, 10, 20))
            invisible = index < 245
            conn.execute(
                "INSERT INTO corpus_answers (keywords_hash, answer_keywords, group_id, count, time, messages_json) "
                "VALUES (?, ?, 0, ?, ?, ?)",
                (
                    keywords_hash,
                    f"[CQ:face,id=base-{index}]" if invisible else f"base-{index}",
                    base_count,
                    now,
                    '["[CQ:image,id=x]"]' if invisible else f'["回复{index}"]',
                ),
            )
            for answer_index in range(rng.randrange(1, 4)):
                conn.execute(
                    "INSERT INTO corpus_answers "
                    "(keywords_hash, answer_keywords, group_id, count, time, messages_json) "
                    "VALUES (?, ?, 0, ?, ?, ?)",
                    (
                        keywords_hash,
                        (
                            f"[CQ:face,id=random-{index}-{answer_index}]"
                            if invisible
                            else f"random-{index}-{answer_index}"
                        ),
                        rng.choice((-4, 0, 2, 7)),
                        rng.choice(time_choices),
                        '["[CQ:face,id=2]"]' if invisible else f'["随机回复{index}"]',
                    ),
                )
        conn.execute(
            "INSERT INTO corpus_answers (keywords_hash, answer_keywords, group_id, count, time, messages_json) "
            "VALUES ('random-245', 'private', 123, 1000000, ?, '[\"不共享\"]')",
            (now,),
        )

    traced_queries = []
    with sqlite3.connect(db_path) as conn:
        conn.set_trace_callback(traced_queries.append)
        snapshot = build_hot_snapshot(conn, as_of_unix=now)

    aggregation_queries = [query for query in traced_queries if "GROUP BY c.keywords_hash" in query]
    assert len(aggregation_queries) == 1
    assert len(snapshot["pool"]) == HOT_SNAPSHOT_MAX_CANDIDATES
    assert all(len(snapshot["recent"][period]) == HOT_SNAPSHOT_MAX_CANDIDATES for period in HOT_CORPUS_PERIOD_SEC)

    for mode, period in [("pool", "day"), *(("recent", name) for name in HOT_CORPUS_PERIOD_SEC)]:
        expected = store.aggregate_hot_keywords(mode=mode, period=period, limit=80)
        actual = select_hot_snapshot_items(snapshot, mode=mode, period=period, limit=80)
        assert actual == expected
        assert len(actual) == 75  # 245 invisible top candidates still consume the 320-row SQL bound.


def test_candidate_aggregation_keeps_time_and_score_boundaries_and_answer_limit_order(tmp_path) -> None:
    now = 2_000_000_000
    cutoffs = {period: now - seconds for period, seconds in HOT_CORPUS_PERIOD_SEC.items()}
    db_path = tmp_path / "stats.db"
    store = CorpusStore(db_path)
    groups = {
        "pool-zero": (cutoffs["month"] - 1, 0),
        "day-before": (cutoffs["day"] - 1, 7),
        "day-at": (cutoffs["day"], 0),
        "week-before": (cutoffs["week"] - 1, 8),
        "week-at": (cutoffs["week"], -3),
        "month-before": (cutoffs["month"] - 1, 9),
        "month-at": (cutoffs["month"], 2),
        "tie-b": (now, 5),
        "tie-a": (now, 5),
        "answer-limit": (now, 271),
    }
    with store._connect() as conn:
        for keywords, (answer_time, count) in groups.items():
            conn.execute(
                "INSERT INTO corpus_contexts (keywords_hash, keywords, time) VALUES (?, ?, ?)",
                (keywords, keywords, now),
            )
            if keywords == "answer-limit":
                answers = [
                    ("[CQ:face,id=1]", 100, '["[CQ:image,id=x]"]'),
                    ("[CQ:face,id=2]", 90, '["[CQ:image,id=x]"]'),
                    ("[CQ:face,id=3]", 80, '["[CQ:image,id=x]"]'),
                    ("visible-answer", 1, "[]"),
                ]
            else:
                answers = [(f"reply-{keywords}", count, f'["{keywords}"]')]
            conn.executemany(
                "INSERT INTO corpus_answers "
                "(keywords_hash, answer_keywords, group_id, count, time, messages_json) "
                "VALUES (?, ?, 0, ?, ?, ?)",
                [(keywords, answer, score, answer_time, messages) for answer, score, messages in answers],
            )

    snapshot = build_hot_snapshot_from_database(db_path, as_of_unix=now)
    pool_scores = {row["keywords"]: row["score"] for row in snapshot["pool"]}
    day_scores = {row["keywords"]: row["score"] for row in snapshot["recent"]["day"]}
    week_scores = {row["keywords"]: row["score"] for row in snapshot["recent"]["week"]}
    month_scores = {row["keywords"]: row["score"] for row in snapshot["recent"]["month"]}

    assert pool_scores["pool-zero"] == 0
    assert "pool-zero" not in month_scores  # No matching rows are not a score of zero.
    assert day_scores["day-at"] == 0
    assert "day-before" not in day_scores
    assert "day-before" in week_scores
    assert "week-before" not in week_scores and "week-before" in month_scores
    assert "month-before" not in month_scores
    assert week_scores["week-at"] == -3
    assert month_scores["month-at"] == 2
    assert [row["keywords"] for row in snapshot["recent"]["day"] if row["score"] == 5] == ["tie-a", "tie-b"]
    answer_limit = next(row for row in snapshot["recent"]["day"] if row["keywords"] == "answer-limit")
    assert answer_limit["answers"] == []
    assert not any(
        item["keywords"] == "answer-limit"
        for item in select_hot_snapshot_items(snapshot, mode="recent", period="day", limit=80)
    )


def test_long_keywords_and_fifo(tmp_path) -> None:
    path = tmp_path / HOT_SNAPSHOT_FILENAME
    snapshot = make_snapshot(int(time.time()))
    snapshot["pool"][0]["keywords"] = "x" * 600
    write_hot_snapshot(path, snapshot)
    assert read_hot_snapshot(path)["pool"][0]["keywords"] == "x" * 600
    path.unlink()
    os.mkfifo(path)
    with pytest.raises(HotSnapshotError):
        read_hot_snapshot(path)
