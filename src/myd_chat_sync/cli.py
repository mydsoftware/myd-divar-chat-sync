"""Command-line tools for Divar chat synchronization."""
from __future__ import annotations

import argparse
import os
import sys

from dotenv import load_dotenv

from myd_chat_sync.divar_snapshot import extract_conversations, load_snapshot, write_manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="myd-chat-sync")
    subparsers = parser.add_subparsers(dest="command")
    discover = subparsers.add_parser(
        "discover",
        help="استخراج شناسه گفتگوها از JSON ساختار صفحه /chat دیوار",
    )
    discover.add_argument("--snapshot", required=True, help="مسیر JSON خروجی ابزار بررسی صفحه")
    discover.add_argument("--output", default="conversation_ids.json", help="مسیر فایل manifest")
    return parser


def main() -> int:
    load_dotenv()
    args = build_parser().parse_args()

    if args.command == "discover":
        try:
            conversations = extract_conversations(load_snapshot(args.snapshot))
            write_manifest(conversations, args.output)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        print(f"تعداد شناسه‌های یکتای گفتگو: {len(conversations)}")
        print(f"فایل خروجی: {args.output}")
        return 0

    collector = (os.getenv("MYD_COLLECTOR") or "none").strip().lower()
    if collector == "none":
        print(
            "Collector زنده دیوار هنوز فعال نشده است؛ فقط کشف شناسه از snapshot پشتیبانی می‌شود.",
            file=sys.stderr,
        )
        return 2

    print(f"Collector ناشناخته یا ثبت‌نشده: {collector}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
