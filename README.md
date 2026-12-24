# MYD Divar Chat Sync

ابزار آرشیو و همگام‌سازی افزایشی گفتگوهای حساب دیوار با یک Google Spreadsheet؛ با هسته مشترک و کلاینت‌های مستقل Windows و Android Native.

> وضعیت: هسته مشترک داده، کشف شناسه گفتگوها از snapshot صفحه /chat و واردسازی پیام‌ها از snapshot DOM آماده است. پیمایش خودکار همه گفتگوها و Collector تمام‌خودکار هنوز تکمیل نشده است.

## معماری فعلی

- **Shared Python Core:** مدل داده، نرمال‌سازی، اعتبارسنجی و dedup.
- **DOM Importer:** تبدیل snapshot پیام‌های صفحه گفتگو به SyncBatch.
- **Direct Google Sheets API:** اتصال مستقیم هر دستگاه با OAuth 2.0؛ بدون Apps Script، سرور واسط یا GitHub Actions.
- **Local OAuth credentials:** هر دستگاه فایل token محلی خودش را دارد؛ فایل‌ها نباید وارد Git شوند.

## نصب Windows

```powershell
git clone https://github.com/mydsoftware/myd-divar-chat-sync.git
cd myd-divar-chat-sync
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

## راه‌اندازی Google API (یک‌بار)

1. در Google Cloud Console یک Project بسازید.
2. Google Sheets API را برای پروژه فعال کنید.
3. OAuth consent screen را پیکربندی کنید و حساب Google مالک Sheet را در Test users اضافه کنید.
4. یک OAuth Client ID از نوع **Desktop app** بسازید.
5. فایل JSON دانلودشده را در ریشه پروژه با نام `credentials.json` قرار دهید.
6. شناسه Spreadsheet را از URL بردارید؛ قسمت بین `/d/` و `/edit`.

در PowerShell:

```powershell
$env:MYD_GOOGLE_SPREADSHEET_ID = "YOUR_SPREADSHEET_ID"
myd-chat-sync sheets-auth
myd-chat-sync sheets-check
```

در نخستین اجرا مرورگر برای تأیید دسترسی باز می‌شود. فایل `token.json` به‌صورت محلی ایجاد می‌شود و Refresh Token را نگه می‌دارد. `credentials.json` و `token.json` محرمانه‌اند و نباید commit یا برای دیگران ارسال شوند.

## اجرای واردسازی و همگام‌سازی

ابتدا فقط SyncBatch را بسازید:

```powershell
myd-chat-sync import-dom --snapshot .\conversation-messages.json --output .\sync-batch.json
```

بعد از موفقیت `sheets-check`، ارسال مستقیم را اجرا کنید:

```powershell
myd-chat-sync import-dom --snapshot .\conversation-messages.json --output .\sync-batch.json --push
```

ارسال مجدد یک batch، پیام‌هایی را که `message_key` آن‌ها قبلاً در Sheet وجود دارد دوباره درج نمی‌کند.


## Windows Auto Collector

راهنمای نصب، ساخت Profile، جمع‌آوری یک‌باره و اجرای دوره‌ای در [docs/WINDOWS_AUTO_COLLECTOR.md](docs/WINDOWS_AUTO_COLLECTOR.md) قرار دارد. نصب وابستگی:

```powershell
python -m pip install -e ".[windows,dev]"
python -m playwright install chromium
myd-chat-sync profiles --create personal
myd-chat-sync collect-windows --profile personal --max-chats 10
```

برای ارسال صف به Google Sheets، پس از تنظیم OAuth و Spreadsheet، فرمان را با `--sync` اجرا کنید. این گزینه فقط روی دستگاه تعیین‌شده به‌عنوان writer فعال شود.

## Android Native

نسخه Android Native در فاز مستقل Kotlin/WebView پیاده‌سازی خواهد شد؛ روش Termux در معماری هدف نهایی نیست.

<!-- legacy Termux setup retained below for historical reference until Android Native release -->
## Android / Termux (Legacy)

```bash
pkg update
pkg install python git
git clone https://github.com/mydsoftware/myd-divar-chat-sync.git
cd myd-divar-chat-sync
python -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

فایل OAuth Desktop client را با نام `credentials.json` به‌صورت امن به دستگاه منتقل کنید. سپس:

```bash
export MYD_GOOGLE_SPREADSHEET_ID="YOUR_SPREADSHEET_ID"
export MYD_GOOGLE_OPEN_BROWSER=0
myd-chat-sync sheets-auth
myd-chat-sync sheets-check
```

در Termux، URL چاپ‌شده را در مرورگر همان گوشی باز کنید تا callback به سرور محلی Termux برگردد. توکن OAuth هر دستگاه جداگانه ساخته می‌شود؛ `token.json` ویندوز را در گوشی کپی نکنید.

## متغیرهای محیطی

| متغیر | کاربرد |
|---|---|
| `MYD_GOOGLE_SPREADSHEET_ID` | شناسه فایل Google Spreadsheet |
| `MYD_GOOGLE_CLIENT_SECRETS` | مسیر OAuth client JSON؛ پیش‌فرض `credentials.json` |
| `MYD_GOOGLE_TOKEN` | مسیر توکن محلی؛ پیش‌فرض `token.json` |
| `MYD_GOOGLE_OPEN_BROWSER` | بازکردن خودکار مرورگر؛ پیش‌فرض در Windows روشن و در Termux خاموش |

## قرارداد داده و محدودیت هم‌زمانی

- ستون‌های جدید به انتهای Header اضافه می‌شوند؛ ستون‌های قبلی جابه‌جا نمی‌شوند.
- پیام قدیمی حذف نمی‌شود.
- Dedup بر اساس `message_key` است.
- نوشتن پیام‌ها، به‌روزرسانی گفتگوها و SyncLog از طریق یک درخواست values.batchUpdate انجام می‌شود.
- Google Sheets قید یکتایی و تراکنش شرطی برای `message_key` ندارد. بنابراین در این معماری مستقیم، فقط **یک دستگاه/فرآیند باید هم‌زمان نویسنده باشد**. اجرای هم‌زمان Windows و Termux ممکن است در فاصله خواندن و نوشتن باعث race و درج تکراری شود.
- شیت‌های Ads و Contacts فعلاً ایجاد می‌شوند، اما منطق استخراج و upsert مستقل آن‌ها در این نسخه فعال نیست.

## وضعیت Collector

این پروژه فعلاً snapshot یک گفتگو را import می‌کند. پیمایش خودکار تمام گفتگوها، بارگذاری کامل تاریخچه و دریافت مستقل پیام‌ها بدون مرورگر احراز هویت‌شده هنوز تکمیل نشده است. اتصال مستقیم Sheets به‌تنهایی این قابلیت‌های جمع‌آوری را ایجاد نمی‌کند.

جزئیات API رسمی دیوار: [docs/DIVAR_API_FINDINGS.md](docs/DIVAR_API_FINDINGS.md)
راهنمای اتصال مستقیم: [docs/DIRECT_GOOGLE_SHEETS.md](docs/DIRECT_GOOGLE_SHEETS.md)
