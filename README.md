# MYD Divar Chat Sync

سامانه آرشیو و همگام‌سازی افزایشی گفتگوهای حساب دیوار با یک Google Sheets مرکزی؛ با سه محیط اجرای مستقل: Windows، Android/Termux و GitHub Actions.

> وضعیت: هسته مشترک، Gateway مرکزی، کشف شناسه گفتگو و واردسازی خروجی پیام‌های DOM آماده‌اند. پیمایش خودکار همه گفتگوها و Collector تمام‌خودکار هنوز فعال نشده است.

## معماری
- **Shared Python Core:** مدل داده، نرمال‌سازی، اعتبارسنجی و dedup.
- **Conversation Discovery:** استخراج شناسه گفتگوها از `controls[].href` در snapshot صفحه رسمی /chat.
- **Collectors:** آداپتورهای مستقل برای Windows، Android/Termux و GitHub Actions.
- **Google Apps Script Gateway:** دروازه مرکزی نوشتن در Sheets با Lock و dedup.
- **GitHub Actions:** اجرای دستی و زمان‌بندی‌شده با Secrets مستقل.

## کشف شناسه گفتگوها از snapshot

پس از ورود به حساب دیوار، صفحه `https://divar.ir/chat` را باز کنید و گزارش ساختار صفحه را ذخیره کنید. برای پوشش چت‌های قدیمی‌تر، ناحیه فهرست گفتگوها را تا انتها پیمایش و گزارش را دوباره تهیه کنید.

```bash
python -m pip install -e .
myd-chat-sync discover --snapshot page-structure.json --output conversation_ids.json
```

این فرمان فقط شناسه‌های گفتگو را استخراج می‌کند؛ پیام‌ها را دریافت یا به Google Sheets ارسال نمی‌کند. چت پستچی حذف می‌شود و شناسه‌های UUID و کوتاه پشتیبانی می‌شوند.\n\n## واردسازی پیام‌های استخراج‌شده از DOM\n\nدر صفحه یک گفتگوی بازشده، خروجی JSON ابزار Console که شامل `conversation_id`، `captured_at` و آرایه `messages` است را ذخیره کنید. سپس: \n\n```bash\nmyd-chat-sync import-dom --snapshot conversation-messages.json --output sync-batch.json\n```\n\nبرای ارسال همان batch به Google Sheets پس از تنظیم `MYD_SYNC_ENDPOINT` و `MYD_SYNC_TOKEN`: \n\n```bash\nmyd-chat-sync import-dom --snapshot conversation-messages.json --push\n```\n\nفرمان ابتدا فایل SyncBatch را می‌سازد و فقط در صورت تعیین `--push` آن را ارسال می‌کند. فیلد `time` در DOM فقط ساعت نمایشی است و تاریخ/منطقه زمانی ندارد؛ بنابراین `timestamp` در قرارداد برابر زمان ثبت snapshot است و این موضوع با `timestamp_quality=observed_at` مشخص می‌شود. ساعت اصلی دیوار جداگانه در ستون `display_time` ذخیره می‌شود. شناسه‌های DOM مانند `index` و `cache_index` شناسه پیام محسوب نمی‌شوند. کلید fallback از گفتگو، فرستنده، متن، ساعت نمایشی، تاریخ capture و شمارنده پیام‌های کاملاً مشابه ساخته می‌شود؛ در نبود شناسه native تضمین یکتایی مطلق ممکن نیست.

## آرشیو محلی SQLite در Android/Termux

برای واردسازی فایل SyncBatch به پایگاه داده محلی:

```bash
python -m pip install -e .
mkdir -p "$HOME/.local/share/myd-divar-chat"
chmod 700 "$HOME/.local/share/myd-divar-chat"
python -m myd_chat_sync.local_import --input sync-batch.json --db "$HOME/.local/share/myd-divar-chat/archive.sqlite3"
```

این فرمان فایل را با مدل Pydantic اعتبارسنجی می‌کند، گفتگوها و پیام‌ها را به‌صورت تراکنشی و idempotent در SQLite ذخیره می‌کند و نسخه خام JSON را با SHA-256 نگه می‌دارد. فایل نمونه `tests/fixtures/synthetic-sync-batch.json` صرفاً داده آزمایشی است و داده واقعی حساب دیوار نیست. جزئیات: [راهنمای فاز ۲](docs/ANDROID_LOCAL_IMPORT_PHASE2.md).

## داشبورد وب محلی Android/Termux

پس از نصب پروژه، داشبورد محلی را اجرا کنید:

    myd-chat-web --host 127.0.0.1 --port 8765 --db "$HOME/.local/share/myd-divar-chat/archive.sqlite3"

در مرورگر همان گوشی آدرس http://127.0.0.1:8765 را باز کنید. داشبورد امکان مشاهده و جستجوی گفتگوها و پیام‌ها و واردسازی SyncBatch JSON را دارد. سرویس فقط روی loopback اجرا می‌شود و دسترسی LAN ندارد. جزئیات: [راهنمای فاز ۳](docs/ANDROID_LOCAL_WEB_UI_PHASE3.md).

## نصب Windows

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

## نصب Android / Termux

```bash
pkg update
pkg install python git
git clone https://github.com/mydsoftware/myd-divar-chat-sync.git
cd myd-divar-chat-sync
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
```

## پیکربندی Gateway

- `MYD_SYNC_ENDPOINT`: آدرس Web App مربوط به Google Apps Script.
- `MYD_SYNC_TOKEN`: توکن تصادفی مشترک Gateway.
- `DIVAR_API_KEY` و `DIVAR_ACCESS_TOKEN`: فقط در صورت داشتن مجوزهای رسمی Kenar.

فایل `.env` و اطلاعات نشست/توکن را در Git commit نکنید.

## قرارداد داده و dedup

شناسه native پیام اولویت دارد. در نبود آن، کلید deterministic ساخته می‌شود که تضمین یکتایی مطلق ندارد. پیام‌های قدیمی در Sheet حذف نمی‌شوند و درج مجدد با `message_key` کنترل می‌شود.

## وضعیت فازها

1. [x] اسکلت و هسته داده
2. [x] Gateway مرکزی با dedup
3. [x] کشف شناسه از ساختار واقعی صفحه /chat
4. [ ] پیمایش کامل فهرست و تأیید تعداد کل گفتگوها
5. [x] واردسازی پیام‌ها از خروجی DOM و تبدیل به قرارداد مشترک SyncBatch
6. [ ] راه‌اندازی واقعی Google Sheets
7. [ ] تکمیل و آزمون مستقل Windows، Android/Termux و GitHub Actions

جزئیات API و محدودیت‌ها: [docs/DIVAR_API_FINDINGS.md](docs/DIVAR_API_FINDINGS.md)
راهنمای Gateway: [docs/GOOGLE_SHEETS_SETUP.md](docs/GOOGLE_SHEETS_SETUP.md)
