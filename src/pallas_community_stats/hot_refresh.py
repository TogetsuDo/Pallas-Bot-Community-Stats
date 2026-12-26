"""Incremental, single-writer hot ranking job. Run separately from the web server."""

from __future__ import annotations

import argparse
import heapq
import logging
import os
import shutil
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from pallas_community_stats.config import get_settings
from pallas_community_stats.hot_snapshot import (
    HOT_CORPUS_PERIOD_SEC,
    HOT_SNAPSHOT_FILENAME,
    HOT_SNAPSHOT_MAX_CANDIDATES,
    HOT_SNAPSHOT_SCHEMA_VERSION,
    read_hot_snapshot,
    with_answers,
    write_hot_snapshot,
)

PERIODS = ("pool", *HOT_CORPUS_PERIOD_SEC)
LOG = logging.getLogger("hot_refresh")
PAGE = 4096
RESERVE = 1024**3


def track_changes(source: sqlite3.Connection) -> str:
    """Install capture before the first scan. The generation identifies the source database."""
    with source:
        source.execute("BEGIN IMMEDIATE")
        source.execute("CREATE TABLE IF NOT EXISTS hot_generation(id TEXT PRIMARY KEY)")
        source.execute(
            "INSERT INTO hot_generation SELECT hex(randomblob(16)) WHERE NOT EXISTS(SELECT 1 FROM hot_generation)"
        )
        source.execute("CREATE TABLE IF NOT EXISTS hot_dirty(id INTEGER PRIMARY KEY AUTOINCREMENT, k TEXT UNIQUE)")
        for action, ref in (("INSERT", "NEW"), ("DELETE", "OLD"), ("UPDATE", "OLD"), ("UPDATE", "NEW")):
            condition = f"{ref}.group_id=0"
            if action == "UPDATE" and ref == "OLD":
                condition += " AND (OLD.keywords_hash != NEW.keywords_hash OR NEW.group_id != 0)"
            source.execute(f"""
                CREATE TRIGGER IF NOT EXISTS hot_{action}_{ref} AFTER {action} ON corpus_answers
                WHEN {condition}
                BEGIN
                    INSERT INTO hot_dirty(k) VALUES({ref}.keywords_hash)
                    ON CONFLICT(k) DO UPDATE SET id=excluded.id;
                END
            """)
        return source.execute("SELECT id FROM hot_generation").fetchone()[0]


def aggregate_sql(table: str) -> str:
    # A row still belongs to the window exactly at its cutoff. Revisit it one second later.
    sums = [f"sum(CASE WHEN t>=:now-{seconds} THEN n END)" for seconds in HOT_CORPUS_PERIOD_SEC.values()]
    deadlines = " ".join(f"WHEN t>=:now-{seconds} THEN t+{seconds}+1" for seconds in HOT_CORPUS_PERIOD_SEC.values())
    return f"""SELECT k,sum(n),{",".join(sums)},min(CASE {deadlines} END)
               FROM {table} GROUP BY k"""


def seed_scores(source: sqlite3.Connection, index: sqlite3.Connection) -> None:
    # Materialize only hash, count and time. Close each read before writing to the scratch database.
    index.execute("CREATE TEMP TABLE seed(k TEXT,n INTEGER,t INTEGER)")
    end = source.execute("SELECT max(rowid) FROM corpus_answers").fetchone()[0]
    cursor = -(2**63)
    while end is not None and cursor < end:
        rows = source.execute(
            """SELECT rowid,keywords_hash,count,time,group_id FROM corpus_answers NOT INDEXED
               WHERE rowid>? AND rowid<=? ORDER BY rowid LIMIT ?""",
            (cursor, end, PAGE),
        ).fetchall()
        if not rows:
            break
        index.executemany("INSERT INTO seed VALUES(?,?,?)", (r[1:4] for r in rows if r[4] == 0))
        cursor = rows[-1][0]


def initialize(source: sqlite3.Connection, index: sqlite3.Connection, generation: str, at: int) -> None:
    if index.execute("SELECT generation FROM metadata").fetchone() == (generation,):
        return
    LOG.info("Building initial ranking index in pages of %d answers", PAGE)
    rows = source.execute("SELECT answers_total FROM corpus_aggregate_stats WHERE id=1").fetchone()
    directory = Path(index.execute("PRAGMA database_list").fetchone()[2]).parent
    # Reserve working space for the sort, ranking indexes and ongoing live writes.
    if rows and shutil.disk_usage(directory).free < RESERVE + 320 * int(rows[0]):
        raise OSError("Insufficient free space for initial ranking index")
    seed_scores(source, index)
    index.execute("DELETE FROM metadata")
    index.execute("DROP TABLE IF EXISTS scores")
    index.execute(
        "CREATE TABLE scores(k TEXT PRIMARY KEY,pool INTEGER,day INTEGER,week INTEGER,month INTEGER,due INTEGER)"
    )
    index.execute("INSERT INTO scores " + aggregate_sql("seed"), {"now": at})
    index.execute("DROP TABLE seed")
    for column in (*PERIODS, "due"):
        index.execute(f"CREATE INDEX rank_{column} ON scores({column}) WHERE {column} IS NOT NULL")
    index.execute("INSERT INTO metadata VALUES(?)", (generation,))
    index.commit()
    LOG.info("Built initial ranking index")


def update_scores(source: sqlite3.Connection, index: sqlite3.Connection, keys: list[str], at: int) -> None:
    table = "(SELECT keywords_hash AS k,count AS n,time AS t FROM corpus_answers WHERE keywords_hash=:k AND group_id=0)"
    sql = aggregate_sql(table)
    with index:
        for key in keys:
            index.execute("DELETE FROM scores WHERE k=?", (key,))
            rows = source.execute(sql, {"now": at, "k": key}).fetchall()
            index.executemany("INSERT INTO scores VALUES(?,?,?,?,?,?)", rows)


def catch_up(source: sqlite3.Connection, index: sqlite3.Connection, at: int) -> int:
    end = source.execute("SELECT max(id) FROM hot_dirty").fetchone()[0]
    changed = 0
    while end is not None:
        batch = source.execute("SELECT id,k FROM hot_dirty WHERE id<=? ORDER BY id LIMIT 256", (end,)).fetchall()
        if not batch:
            break
        update_scores(source, index, [row[1] for row in batch], at)
        # Commit scores before acknowledging. A racing write has a new id and survives this delete.
        with source:
            source.executemany("DELETE FROM hot_dirty WHERE id=?", [(row[0],) for row in batch])
        changed += len(batch)
    while rows := index.execute("SELECT k FROM scores WHERE due<=? ORDER BY due LIMIT 256", (at,)).fetchall():
        update_scores(source, index, [row[0] for row in rows], at)
        changed += len(rows)
    return changed


def ranked_rows(source: sqlite3.Connection, index: sqlite3.Connection, period: str) -> list[sqlite3.Row]:
    def candidates():
        cutoff = None
        count = 0
        for key, score in index.execute(
            f"SELECT k,{period} FROM scores WHERE {period} IS NOT NULL ORDER BY {period} DESC"
        ):
            if cutoff is not None and score < cutoff:
                break
            row = source.execute(
                "SELECT keywords_hash,keywords,? AS score FROM corpus_contexts WHERE keywords_hash=?", (score, key)
            ).fetchone()
            if row is not None:
                count += 1
                if count == HOT_SNAPSHOT_MAX_CANDIDATES:
                    cutoff = score
                yield row

    return heapq.nsmallest(HOT_SNAPSHOT_MAX_CANDIDATES, candidates(), key=lambda row: (-row["score"], row["keywords"]))


def refresh(db: Path, *, as_of: int | None = None) -> None:
    import fcntl

    if not db.is_file():
        raise FileNotFoundError(db)
    if shutil.disk_usage(db.parent).free < RESERVE:
        raise OSError("Insufficient space for ranking refresh")
    target = db.parent / HOT_SNAPSHOT_FILENAME
    with (db.parent / ".hot-refresh.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with (
            closing(sqlite3.connect(db.resolve().as_uri() + "?mode=rw", uri=True, timeout=10)) as source,
            closing(sqlite3.connect(db.with_name(db.name + ".hot.sqlite"))) as index,
        ):
            source.row_factory = sqlite3.Row
            generation = track_changes(source)
            index.execute("PRAGMA temp_store=FILE")
            index.execute("PRAGMA cache_size=-32768")
            index.execute("PRAGMA temp.cache_size=-16384")
            index.execute("CREATE TABLE IF NOT EXISTS metadata(generation TEXT)")
            initialize(source, index, generation, as_of or int(time.time()))
            at = as_of or int(time.time())
            changed = catch_up(source, index, at)
            rows = {period: ranked_rows(source, index, period) for period in PERIODS}
            candidates = with_answers(source, rows, at)
            snapshot = {
                "schema_version": HOT_SNAPSHOT_SCHEMA_VERSION,
                "as_of_unix": at,
                "pool": candidates.pop("pool"),
                "recent": candidates,
            }
            write_hot_snapshot(target, snapshot)
            LOG.info("Refreshed %d changed or expired keywords; snapshot as of %d", changed, at)


def main() -> None:
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    if not settings.corpus_enabled:
        raise SystemExit("Corpus disabled")
    parser = argparse.ArgumentParser(description="Refresh corpus rankings or check the published snapshot")
    parser.add_argument("--check", action="store_true", help="fail if missing, damaged or over two hours old")
    args = parser.parse_args()
    if args.check:
        snapshot = read_hot_snapshot(settings.db_path.parent / HOT_SNAPSHOT_FILENAME)
        age = int(time.time()) - snapshot["as_of_unix"]
        LOG.info("Published ranking snapshot age: %ds", age)
        if age > 7200:
            raise SystemExit("Ranking snapshot is stale")
        return
    started = time.monotonic()
    refresh(settings.db_path)
    LOG.info("Ranking refresh took %.1fs", time.monotonic() - started)


if __name__ == "__main__":
    main()
