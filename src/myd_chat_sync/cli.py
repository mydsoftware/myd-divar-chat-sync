"""Command-line tools for Divar chat synchronization."""
from __future__ import annotations

import argparse
import json
import os
import sys

from dotenv import load_dotenv

from myd_chat_sync.divar_dom import dom_snapshot_to_batch
from myd_chat_sync.divar_snapshot import extract_conversations, load_snapshot, write_manifest
from myd_chat_sync.google_sheets import GoogleSheetsClient, GoogleSheetsError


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
    import_dom.add_argument("--source", default="windows", help="شناسه محیط جمع‌آوری")
    import_dom.add_argument(
        "--push",
        action="store_true",
        help="ارسال مستقیم به Google Sheets API با OAuth 2.0",
    )

    auth = subparsers.add_parser(
        "sheets-auth",
        help="دریافت مجوز OAuth برای اتصال مستقیم به Google Sheets",
    )
    auth.add_argument(
        "--credentials",
        default=os.getenv("MYD_GOOGLE_CLIENT_SECRETS", "credentials.json"),
        help="مسیر فایل OAuth Desktop client",
    )
    auth.add_argument(
        "--token",
        default=os.getenv("MYD_GOOGLE_TOKEN", "token.json"),
        help="مسیر ذخیره محلی OAuth token",
    )

    subparsers.add_parser(
        "sheets-check",
        help="بررسی دسترسی خواندن Spreadsheet بدون تغییر داده‌ها",
    )

    return parser


def main() -> int:
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args()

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

    if args.command == "sheets-auth":
        try:
            GoogleSheetsClient(
                credentials_file=args.credentials,
                token_file=args.token,
            )
        except GoogleSheetsError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        print(f"OAuth با موفقیت انجام شد. فایل توکن محلی: {args.token}")
        print("این فایل را در Git یا فضای عمومی قرار ندهید.")
        return 0

    if args.command == "sheets-check":
        try:
            result = GoogleSheetsClient().check_access()
        except GoogleSheetsError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        print(json.dumps(result, ensure_ascii=False, indent=2))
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
                result = GoogleSheetsClient().push(batch)
                print(
                    "ارسال مستقیم موفق: "
                    f"دریافتی={result.get('messages_received', 0)}، "
                    f"ثبت‌شده={result.get('messages_inserted', 0)}، "
                    f"تکراری/ردشده={result.get('messages_skipped', 0)}"
                )
        except (ValueError, TypeError, OSError, GoogleSheetsError) as exc:
            print(str(exc), file=sys.stderr)
            return 2
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
