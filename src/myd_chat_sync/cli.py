"""CLI entry point. Collection remains disabled until a verified adapter is installed."""
from __future__ import annotations

import argparse
import os
import sys
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from myd_chat_sync.gateway import GatewayError, SheetsGateway
from myd_chat_sync.models import SyncBatch


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="MYD Divar Chat Sync")
    parser.add_argument("--dry-run", action="store_true", help="Validate empty batch without uploading")
    args = parser.parse_args()

    collector = os.getenv("MYD_COLLECTOR", "none").strip().lower()
    if collector == "none":
        print("Collector دیوار هنوز پیکربندی/تأیید نشده است؛ هیچ پیامی استخراج نشد.", file=sys.stderr)
        return 2

    # Deliberately fail closed until a reviewed collector is registered.
    print(f"Collector ناشناخته یا ثبت‌نشده: {collector}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
