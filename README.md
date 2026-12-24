# MYD Divar Chat Sync

سامانه آرشیو و همگام‌سازی افزایشی گفتگوهای حساب دیوار با یک Google Sheets مرکزی؛ با سه محیط اجرای مستقل: Windows، Android/Termux و GitHub Actions.

> وضعیت: اسکلت مهندسی اولیه. اتصال واقعی به رابط گفتگوهای دیوار هنوز پیاده‌سازی نشده است؛ تا زمان بررسی روش احراز هویت و ساختار واقعی داده، هیچ استخراج موفقی ادعا نمی‌شود.

## معماری

- **Shared Python Core:** مدل داده، نرمال‌سازی، اعتبارسنجی، ساخت کلید یکتا و CLI مشترک.
- **Collectors:** آداپتورهای مستقل برای Windows، Android/Termux و GitHub Actions. هر آداپتور فقط داده مجاز و قابل دسترس همان محیط را جمع‌آوری می‌کند.
- **Google Apps Script Gateway:** دروازه مرکزی نوشتن در Sheets با `LockService` برای سریال‌سازی درخواست‌های هم‌زمان و جلوگیری از درج تکراری.
- **Google Sheets:** آرشیو مرکزی و قابل مشاهده.
- **GitHub Actions:** اجرای دستی و زمان‌بندی‌شده؛ نیازمند Secretهای مستقل و نشست معتبر دیوار است.

## برگه‌های Google Sheets

- `Chats`: فهرست گفتگوها
- `Messages`: پیام‌ها، با `message_key` یکتا
- `Ads`: اطلاعات آگهی مرتبط
- `Contacts`: اطلاعات مخاطب (فقط فیلدهای قابل استخراج)
- `SyncLog`: گزارش اجرا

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

## پیکربندی

متغیرهای محیطی:

- `MYD_SYNC_ENDPOINT`: آدرس Web App مربوط به Google Apps Script.
- `MYD_SYNC_TOKEN`: توکن تصادفی مشترک برای دروازه (در Secretهای GitHub و محیط محلی نگهداری شود).
- `MYD_COLLECTOR`: نام آداپتور فعال؛ تا زمان پیاده‌سازی آداپتور دیوار، مقدار پیش‌فرض `none` است.

فایل `.env` را در Git commit نکنید. برای تنظیم محلی از `.env.example` استفاده کنید.

## قرارداد داده

هر پیام باید `chat_id` پایدار داشته باشد. در صورت وجود شناسه پایدار پیام از آن استفاده می‌شود؛ در غیر این صورت کلید deterministic بر اساس فیلدهای نرمال‌شده ساخته می‌شود و ممکن است در پیام‌های هم‌متن/هم‌زمان ابهام داشته باشد. این fallback باید در گزارش مشخص باشد. هرگز شناسه مصنوعی را به‌عنوان شناسه رسمی دیوار معرفی نکنید.

## اجرای تست‌ها

```bash
python -m pytest
```

## اتصال رسمی به گفتگوهای دیوار

یافته‌های API رسمی، مجوزهای موردنیاز، محدودیت فهرست گفتگوها و طرح Backfill/Webhook در [docs/DIVAR_API_FINDINGS.md](docs/DIVAR_API_FINDINGS.md) مستند شده است. کلاینت فقط‌خواندنی Kenar و تبدیل پاسخ گفتگو به قرارداد مشترک در هسته اضافه شده‌اند؛ دریافت زنده هنوز به مجوزهای واقعی و کشف شناسه گفتگوها نیاز دارد.

## راه‌اندازی Google Sheets\n\nراهنمای کامل انتشار Gateway و تنظیم Script Properties در [docs/GOOGLE_SHEETS_SETUP.md](docs/GOOGLE_SHEETS_SETUP.md) قرار دارد.\n\n## وضعیت فازها

1. [x] ایجاد مخزن و اسکلت اولیه
2. [x] هسته مدل داده و دروازه مرکزی اتمیک (نسخه اولیه)
3. [ ] بررسی ساختار واقعی گفتگوهای دیوار و طراحی Collector
4. [ ] اتصال و تست واقعی Google Sheets
5. [ ] تکمیل Windows و Android/Termux
6. [ ] تکمیل GitHub Actions، تست هم‌زمانی و ممیزی امنیتی

## امنیت

کوکی/توکن نشست دیوار و Google credentials را در سورس، خروجی CLI، لاگ یا فایل‌های عمومی قرار ندهید. اطلاعات گفتگوها در مخزن GitHub ذخیره نمی‌شوند. دروازه Apps Script را فقط با دسترسی محدود و توکن تصادفی استفاده کنید و در صورت افشا آن را rotate کنید.
