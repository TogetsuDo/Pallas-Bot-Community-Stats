from __future__ import annotations

import json
import os
import sqlite3
import stat
import tempfile
import time
from pathlib import Path
from typing import Any

from pallas_community_stats.corpus_store import HOT_CORPUS_PERIOD_SEC
from pallas_community_stats.corpus_util import loads_messages, plain_message_text

HOT_SNAPSHOT_FILENAME = "corpus_hot_rankings.json"
HOT_SNAPSHOT_SCHEMA_VERSION = 1
HOT_SNAPSHOT_MAX_BYTES = 4 * 1024 * 1024
HOT_SNAPSHOT_MAX_LIMIT = 80
HOT_SNAPSHOT_MAX_CANDIDATES = HOT_SNAPSHOT_MAX_LIMIT * 4
HOT_SNAPSHOT_MAX_ANSWERS = 3
HOT_SNAPSHOT_MAX_MESSAGE_LENGTH = 120
HOT_SNAPSHOT_FUTURE_SKEW_SEC = 300


class HotSnapshotError(RuntimeError):
    pass


def _representative(answer_keywords: str, messages_json: str) -> str:
    message = next(
        (text for raw in loads_messages(messages_json) if (text := plain_message_text(str(raw)))),
        "",
    )
    if not message:
        message = plain_message_text(answer_keywords)
    return message if len(message) <= HOT_SNAPSHOT_MAX_MESSAGE_LENGTH else message[:117] + "…"


def _query_candidates(conn: sqlite3.Connection, *, as_of_unix: int) -> dict[str, list[dict[str, Any]]]:
    periods = {period: as_of_unix - seconds for period, seconds in HOT_CORPUS_PERIOD_SEC.items()}
    rows = conn.execute(
        """
        WITH scores AS (
            SELECT c.keywords_hash, c.keywords,
                SUM(a.count) AS pool_score,
                SUM(CASE WHEN a.time >= ? THEN a.count END) AS day_score,
                SUM(CASE WHEN a.time >= ? THEN a.count END) AS week_score,
                SUM(CASE WHEN a.time >= ? THEN a.count END) AS month_score
            FROM corpus_answers a
            INNER JOIN corpus_contexts c ON c.keywords_hash = a.keywords_hash
            WHERE a.group_id = 0
            GROUP BY c.keywords_hash
        ), pool AS (
            SELECT keywords_hash, keywords, 'pool' AS period, pool_score AS score
            FROM scores
            WHERE pool_score IS NOT NULL
            ORDER BY pool_score DESC, keywords ASC
            LIMIT ?
        ), day AS (
            SELECT keywords_hash, keywords, 'day' AS period, day_score AS score
            FROM scores
            WHERE day_score IS NOT NULL
            ORDER BY day_score DESC, keywords ASC
            LIMIT ?
        ), week AS (
            SELECT keywords_hash, keywords, 'week' AS period, week_score AS score
            FROM scores
            WHERE week_score IS NOT NULL
            ORDER BY week_score DESC, keywords ASC
            LIMIT ?
        ), month AS (
            SELECT keywords_hash, keywords, 'month' AS period, month_score AS score
            FROM scores
            WHERE month_score IS NOT NULL
            ORDER BY month_score DESC, keywords ASC
            LIMIT ?
        )
        SELECT keywords_hash, keywords, period, score FROM pool
        UNION ALL
        SELECT keywords_hash, keywords, period, score FROM day
        UNION ALL
        SELECT keywords_hash, keywords, period, score FROM week
        UNION ALL
        SELECT keywords_hash, keywords, period, score FROM month
        ORDER BY period ASC, score DESC, keywords ASC
        """,
        (
            periods["day"],
            periods["week"],
            periods["month"],
            HOT_SNAPSHOT_MAX_CANDIDATES,
            HOT_SNAPSHOT_MAX_CANDIDATES,
            HOT_SNAPSHOT_MAX_CANDIDATES,
            HOT_SNAPSHOT_MAX_CANDIDATES,
        ),
    ).fetchall()

    ranked_candidates: dict[str, list[sqlite3.Row]] = {period: [] for period in ("pool", *periods)}
    for row in rows:
        ranked_candidates[str(row["period"])].append(row)
    return with_answers(conn, ranked_candidates, as_of_unix)


def with_answers(
    conn: sqlite3.Connection, ranked_candidates: dict[str, list[sqlite3.Row]], as_of_unix: int
) -> dict[str, list[dict[str, Any]]]:
    periods = {period: as_of_unix - seconds for period, seconds in HOT_CORPUS_PERIOD_SEC.items()}

    candidates: dict[str, list[dict[str, Any]]] = {}
    for period, candidate_rows in ranked_candidates.items():
        answer_cutoff = periods.get(period)
        answer_time_filter = "AND time >= ?" if answer_cutoff is not None else ""
        keyword_params: tuple[object, ...] = (answer_cutoff,) if answer_cutoff is not None else ()
        period_candidates = []
        for row in candidate_rows:
            answers = conn.execute(
                f"""
                SELECT answer_keywords, count, messages_json
                FROM corpus_answers
                WHERE keywords_hash = ? AND group_id = 0 {answer_time_filter}
                ORDER BY count DESC, answer_keywords ASC
                LIMIT ?
                """,
                (str(row["keywords_hash"]), *keyword_params, HOT_SNAPSHOT_MAX_ANSWERS),
            ).fetchall()
            candidate_answers = []
            for answer in answers:
                answer_keywords = str(answer["answer_keywords"] or "")
                message = _representative(answer_keywords, str(answer["messages_json"] or ""))
                if message:
                    candidate_answers.append(
                        {
                            "answer_keywords": answer_keywords,
                            "message": message,
                            "count": int(answer["count"] or 0),
                        }
                    )
            period_candidates.append(
                {
                    "keywords": str(row["keywords"] or ""),
                    "score": int(row["score"] or 0),
                    "answers": candidate_answers,
                }
            )
        candidates[period] = period_candidates
    return candidates


def build_hot_snapshot(conn: sqlite3.Connection, *, as_of_unix: int) -> dict[str, Any]:
    """Build bounded pool/recent candidates using the original query ordering."""
    as_of = int(as_of_unix)
    conn.row_factory = sqlite3.Row
    tables = {str(row[0]) for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if not {"corpus_contexts", "corpus_answers"}.issubset(tables):
        raise HotSnapshotError("database copy does not contain corpus tables")

    conn.execute("BEGIN")
    try:
        candidate_rows = _query_candidates(conn, as_of_unix=as_of)
        snapshot = {
            "schema_version": HOT_SNAPSHOT_SCHEMA_VERSION,
            "as_of_unix": as_of,
            "pool": candidate_rows["pool"],
            "recent": {period: candidate_rows[period] for period in HOT_CORPUS_PERIOD_SEC},
        }
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    _validate_snapshot(snapshot)
    return snapshot


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _integer(value: object) -> bool:
    return type(value) is int and -(2**63) <= value < 2**63


def _validate_snapshot(value: object) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {"schema_version", "as_of_unix", "pool", "recent"}:
        raise HotSnapshotError("invalid hot snapshot structure")
    if (
        not _integer(value["schema_version"])
        or value["schema_version"] != HOT_SNAPSHOT_SCHEMA_VERSION
        or not _integer(value["as_of_unix"])
        or value["as_of_unix"] <= 0
    ):
        raise HotSnapshotError("unsupported hot snapshot version or timestamp")
    recent = value["recent"]
    if not isinstance(recent, dict) or set(recent) != set(HOT_CORPUS_PERIOD_SEC):
        raise HotSnapshotError("invalid hot snapshot periods")

    for candidates in (value["pool"], *recent.values()):
        if not isinstance(candidates, list) or len(candidates) > HOT_SNAPSHOT_MAX_CANDIDATES:
            raise HotSnapshotError("hot snapshot candidate limit exceeded")
        for candidate in candidates:
            if not isinstance(candidate, dict) or set(candidate) != {"keywords", "score", "answers"}:
                raise HotSnapshotError("invalid hot snapshot candidate")
            if (
                not isinstance(candidate["keywords"], str)
                or not _integer(candidate["score"])
                or not isinstance(candidate["answers"], list)
                or len(candidate["answers"]) > HOT_SNAPSHOT_MAX_ANSWERS
            ):
                raise HotSnapshotError("invalid hot snapshot candidate values")
            for answer in candidate["answers"]:
                if not isinstance(answer, dict) or set(answer) != {"answer_keywords", "message", "count"}:
                    raise HotSnapshotError("invalid hot snapshot answer")
                if (
                    not isinstance(answer["answer_keywords"], str)
                    or not isinstance(answer["message"], str)
                    or len(answer["message"]) > HOT_SNAPSHOT_MAX_MESSAGE_LENGTH
                    or not _integer(answer["count"])
                ):
                    raise HotSnapshotError("invalid hot snapshot answer values")
    return value


def _readonly_connection(path: Path) -> sqlite3.Connection:
    uri = f"{path.resolve().as_uri()}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=30.0)


def build_hot_snapshot_from_database(db_path: Path, *, as_of_unix: int) -> dict[str, Any]:
    """Read a stopped SQLite database directly, without writing to or copying it."""
    if not db_path.is_file():
        raise HotSnapshotError("database file does not exist")
    try:
        with _readonly_connection(db_path) as conn:
            return build_hot_snapshot(conn, as_of_unix=as_of_unix)
    except sqlite3.Error as exc:
        raise HotSnapshotError("could not read the corpus database in read-only mode") from exc


def write_hot_snapshot(path: Path, snapshot: dict[str, Any]) -> None:
    value = _validate_snapshot(snapshot)
    try:
        payload = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise HotSnapshotError("hot snapshot cannot be serialized") from exc
    if len(payload) > HOT_SNAPSHOT_MAX_BYTES:
        raise HotSnapshotError("hot snapshot exceeds the file size limit")

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
        dir_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass


def read_hot_snapshot(path: Path, *, now_unix: int | None = None) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        raise HotSnapshotError("hot snapshot is missing or unreadable") from exc
    try:
        with os.fdopen(fd, "rb") as stream:
            metadata = os.fstat(stream.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > HOT_SNAPSHOT_MAX_BYTES:
                raise HotSnapshotError("hot snapshot is not a bounded regular file")
            payload = stream.read(HOT_SNAPSHOT_MAX_BYTES + 1)
        if len(payload) > HOT_SNAPSHOT_MAX_BYTES:
            raise HotSnapshotError("hot snapshot exceeds the file size limit")
    except OSError as exc:
        raise HotSnapshotError("hot snapshot is unreadable") from exc
    try:
        value = json.loads(payload, object_pairs_hook=_unique_object)
    except (UnicodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise HotSnapshotError("hot snapshot is malformed") from exc
    snapshot = _validate_snapshot(value)
    now = int(time.time()) if now_unix is None else int(now_unix)
    age = now - int(snapshot["as_of_unix"])
    if age < -HOT_SNAPSHOT_FUTURE_SKEW_SEC:
        raise HotSnapshotError("hot snapshot timestamp is in the future")
    return snapshot


def select_hot_snapshot_items(
    snapshot: dict[str, Any], *, mode: str, period: str, limit: int
) -> list[dict[str, object]]:
    limit = max(5, min(int(limit), HOT_SNAPSHOT_MAX_LIMIT))
    candidates = snapshot["pool"] if mode == "pool" else snapshot["recent"][period]
    items: list[dict[str, object]] = []
    for candidate in candidates[: limit * 4]:
        label = plain_message_text(candidate["keywords"])
        if not label:
            continue
        answers = [
            {
                "answer_keywords": answer["answer_keywords"],
                "message": plain_message_text(answer["message"]),
                "count": answer["count"],
            }
            for answer in candidate["answers"]
            if plain_message_text(answer["message"])
        ]
        if not answers:
            continue
        items.append({"keywords": label, "score": candidate["score"], "answers": answers})
        if len(items) >= limit:
            break
    return items
