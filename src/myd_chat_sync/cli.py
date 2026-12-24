"""Command-line tools for Divar chat synchronization."""
from __future__ import annotations

import argparse
import json
import os
import sys

from dotenv import load_dotenv

from myd_chat_sync.divar_dom import dom_snapshot_to_batch
from myd_chat_sync.divar_snapshot import extract_conversations, load_snapshot, write_manifest
from myd_chat_sync.gateway import GatewayError, SheetsGateway


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="myd-chat-sync")
    subparsers = parser.add_subparsers(dest="command")

    discover = subparsers.add_parser(
        "discover",
        help="استخراج شناسه گفتگوها از JSON ساختار صفحه /chat دیوار",
    )
    discover.add_argument("--snapshot", required=True, help="مسیر JSON خروجی ابزار بررسی صفحه")
    discover.add_argument("--output", default="conversation_ids.json", help="مسیر فایل manifest")

    import_dom = subparsers.add_parser(
        "import-dom",
        help="تبدیل خروجی استخراج پیام‌های DOM به قرارداد مشترک SyncBatch",
    )
    import_dom.add_argument("--snapshot", required=True, help="مسیر JSON خروجی استخراج پیام")
    import_dom.add_argument("--output", default="sync-batch.json", help="مسیر فایل SyncBatch")
    import_dom.add_argument("--source", default="divar_dom", help="شناسه محیط جمع‌آوری")
    import_dom.add_argument(
        "--push",
        action="store_true",
        help="ارسال batch به Google Sheets؛ نیازمند تنظیم MYD_SYNC_ENDPOINT و MYD_SYNC_TOKEN",
    )

    return parser


def main() -> int:
    load_dotenv()
    args = build_parser().parse_args()

    if args.command == "discover":
        try:
            conversations = extract_conversations(load_snapshot(args.snapshot))
            write_manifest(conversations, args.output)
        except (ValueError, TypeError) as exc:
            print(str(exc), file=sys.stderr)
            return 2
        print(f"تعداد شناسه‌های یکتای گفتگو: {len(conversations)}")
        print(f"فایل خروجی: {args.output}")
        return 0

    if args.command == "import-dom":
        try:
            payload = load_snapshot(args.snapshot)
            batch = dom_snapshot_to_batch(payload, source=args.source)
            with open(args.output, "w", encoding="utf-8") as output:
                json.dump(batch.model_dump(mode="json"), output, ensure_ascii=False, indent=2)
                output.write("\n")
            print(f"تعداد پیام‌های آماده‌شده: {len(batch.messages)}")
            print(f"فایل SyncBatch: {args.output}")
            if args.push:
                result = SheetsGateway().push(batch)
                print(
                    "ارسال موفق: "
                    f"دریافتی={result.get('messages_received', 0)}، "
                    f"ثبت‌شده={result.get('messages_inserted', 0)}"
                )
        except (ValueError, TypeError, OSError, GatewayError) as exc:
            print(str(exc), file=sys.stderr)
            return 2
        return 0

    collector = (os.getenv("MYD_COLLECTOR") or "none").strip().lower()
    if collector == "none":
        print(
            "Collector زنده دیوار هنوز فعال نشده است؛ از discover یا import-dom استفاده کنید.",
            file=sys.stderr,
        )
        return 2

    print(f"Collector ناشناخته یا ثبت‌نشده: {collector}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
