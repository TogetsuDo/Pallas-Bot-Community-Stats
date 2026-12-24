from __future__ import annotations

import argparse
from pathlib import Path

from pallas_community_stats.hot_snapshot import (
    HOT_SNAPSHOT_FILENAME,
    HotSnapshotError,
    build_hot_snapshot_from_database,
    write_hot_snapshot,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build pool and recent hot rankings directly from a stopped SQLite database (read-only)"
    )
    parser.add_argument("--db", required=True, type=Path, help="stopped SQLite database, opened read-only")
    parser.add_argument(
        "--as-of-unix",
        required=True,
        type=int,
        help="actual Unix time represented by the database after all writers have stopped",
    )
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help=f"atomic output file (normally {HOT_SNAPSHOT_FILENAME})",
    )
    args = parser.parse_args()
    if not args.db.is_file():
        parser.error(f"database file does not exist: {args.db}")
    if args.db.resolve() == args.output.resolve():
        parser.error("output must not replace the database")
    try:
        snapshot = build_hot_snapshot_from_database(args.db, as_of_unix=args.as_of_unix)
        write_hot_snapshot(args.output, snapshot)
    except HotSnapshotError as exc:
        parser.error(str(exc))
    print(f"Wrote hot ranking snapshot to {args.output} (as_of={snapshot['as_of_unix']}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
