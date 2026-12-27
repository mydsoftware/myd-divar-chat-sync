"""Command-line entry point for importing SyncBatch JSON into local SQLite."""
from __future__ import annotations

import argparse
import json
import sys

from .local_store import ImportErrorDetail, SQLiteChatStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Import a validated MYD SyncBatch JSON file into a local SQLite archive."
    )
    parser.add_argument("--input", required=True, help="مسیر فایل SyncBatch JSON")
    parser.add_argument(
        "--db", default="data/myd-divar-chat.db",
        help="مسیر SQLite؛ پیش‌فرض data/myd-divar-chat.db",
    )
    parser.add_argument(
        "--max-bytes", type=int, default=50 * 1024 * 1024,
        help="حداکثر حجم ورودی به بایت (پیش‌فرض 50 MiB)",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        store = SQLiteChatStore(args.db)
        result = store.import_file(args.input, max_bytes=args.max_bytes)
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        print(json.dumps({"database_counts": store.counts()}, ensure_ascii=False))
        return 0
    except ImportErrorDetail as exc:
        print(f"خطا: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
