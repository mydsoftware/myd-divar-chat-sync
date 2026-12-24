"""CLI entry point; live collection stays disabled until the Divar adapter is verified."""
from __future__ import annotations

import os
import sys

from dotenv import load_dotenv


def main() -> int:
    load_dotenv()
    collector = (os.getenv("MYD_COLLECTOR") or "none").strip().lower()
    if collector == "none":
        print("Collector دیوار هنوز پیاده‌سازی و تأیید نشده است؛ هیچ پیامی استخراج نشد.", file=sys.stderr)
        return 2

    print(f"Collector ناشناخته یا ثبت‌نشده: {collector}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
