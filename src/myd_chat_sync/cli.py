"""Command-line tools for Divar chat synchronization."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time

from dotenv import load_dotenv

from myd_chat_sync.collectors.windows import (
    DEFAULT_DB,
    BrowserCollectorError,
    WindowsDivarCollector,
    create_profile,
    list_profiles,
)
from myd_chat_sync.divar_dom import dom_snapshot_to_batch
from myd_chat_sync.divar_snapshot import extract_conversations, load_snapshot, write_manifest
from myd_chat_sync.google_sheets import GoogleSheetsClient, GoogleSheetsError
from myd_chat_sync.models import SyncBatch
from myd_chat_sync.queue import SQLiteMessageQueue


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

    profiles = subparsers.add_parser(
        "profiles", help="مدیریت پروفایل‌های مستقل مرورگر دیوار"
    )
    profiles.add_argument("--create", help="ساخت Profile جدید با این نام")

    collect = subparsers.add_parser(
        "collect-windows", help="جمع‌آوری خودکار گفتگوها و پیام‌ها در Windows"
    )
    collect.add_argument("--profile", required=True, help="نام Profile مستقل دیوار")
    collect.add_argument("--database", default=str(DEFAULT_DB), help="مسیر SQLite outbox")
    collect.add_argument("--max-chats", type=int, default=0, help="حداکثر گفتگو؛ صفر یعنی همه")
    collect.add_argument("--inbox-scroll-rounds", type=int, default=100)
    collect.add_argument("--history-scroll-rounds", type=int, default=80)
    collect.add_argument("--login-timeout", type=int, default=300)
    collect.add_argument("--headless", action="store_true")
    collect.add_argument("--watch", action="store_true", help="اجرای دوره‌ای Collector")
    collect.add_argument("--interval", type=int, default=60, help="فاصله اجرا بر حسب ثانیه")
    collect.add_argument("--sync", action="store_true", help="ارسال صف به Google Sheets؛ فقط برای writer منتخب")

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

    if args.command == "profiles":
        try:
            if args.create:
                path = create_profile(args.create)
                print(f"Profile ساخته شد: {path}")
            else:
                profiles_found = list_profiles()
                print("\n".join(profiles_found) if profiles_found else "هنوز Profile ساخته نشده است.")
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        return 0

    if args.command == "collect-windows":
        if args.interval < 5 or args.login_timeout < 1:
            print("interval باید حداقل ۵ ثانیه و login-timeout مثبت باشد.", file=sys.stderr)
            return 2
        try:
            collector = WindowsDivarCollector(
                args.profile,
                database=args.database,
                headless=args.headless,
                login_timeout_seconds=args.login_timeout,
                max_chats=args.max_chats,
                inbox_scroll_rounds=args.inbox_scroll_rounds,
                history_scroll_rounds=args.history_scroll_rounds,
            )
            while True:
                batch, stats = collector.collect_once()
                print(json.dumps(stats, ensure_ascii=False))
                if args.sync:
                    pending = []
                    try:
                        with SQLiteMessageQueue(args.database) as queue:
                            sheets = GoogleSheetsClient()
                            while True:
                                pending = queue.claim_pending(limit=500, lease_seconds=300)
                                if not pending:
                                    break
                                delivery = SyncBatch(
                                    source="windows_playwright",
                                    run_id=batch.run_id,
                                    chats=batch.chats,
                                    messages=[item.message for item in pending],
                                )
                                result = sheets.push(delivery)
                                for item in pending:
                                    if not queue.mark_synced(item.message.message_key, item.lease_token):
                                        raise GoogleSheetsError(
                                            "ثبت synced به‌دلیل انقضای lease انجام نشد."
                                        )
                                print("Google Sheets: " + json.dumps(result, ensure_ascii=False))
                    except (GoogleSheetsError, sqlite3.Error, OSError, ValueError) as exc:
                        print(f"خطای Sync صف: {exc}", file=sys.stderr)
                        try:
                            with SQLiteMessageQueue(args.database) as queue:
                                for item in pending:
                                    queue.mark_failed(item.message.message_key, item.lease_token, str(exc))
                        except sqlite3.Error as queue_exc:
                            print(f"خطا در ثبت وضعیت Retry صف: {queue_exc}", file=sys.stderr)
                        if not args.watch:
                            return 2
                if not args.watch:
                    break
                time.sleep(args.interval)
        except KeyboardInterrupt:
            print("اجرای دوره‌ای متوقف شد.")
        except (BrowserCollectorError, GoogleSheetsError, sqlite3.Error, OSError, ValueError, ImportError) as exc:
            print(f"جمع‌آوری ناموفق بود: {exc}", file=sys.stderr)
            return 2
        return 0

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
