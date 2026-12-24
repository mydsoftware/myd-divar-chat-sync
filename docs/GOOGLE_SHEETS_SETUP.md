# راه‌اندازی Google Sheets Gateway

این راهنما فقط یک بار برای ساخت مقصد مرکزی انجام می‌شود.

## ۱. ساخت Spreadsheet

1. در Google Drive یک Google Spreadsheet جدید بسازید.
2. شناسه Spreadsheet را از URL بردارید؛ بخش بین `/d/` و `/edit`.
3. فایل `google-apps-script/Code.gs` را در یک پروژه Google Apps Script کپی کنید. پروژه می‌تواند مستقل باشد.

## ۲. تنظیم Script Properties

در Apps Script وارد **Project Settings → Script Properties** شوید و دو مقدار اضافه کنید:

- `SPREADSHEET_ID`: شناسه Spreadsheet مقصد.
- `SYNC_TOKEN`: یک رشته تصادفی بلند (حداقل ۳۲ بایت تصادفی). آن را در مخزن GitHub یا کد قرار ندهید.

نمونه تولید توکن در Python:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## ۳. انتشار Web App

1. **Deploy → New deployment → Web app**
2. Execute as: حساب مالک Spreadsheet
3. Who has access: گزینه‌ای که دسترسی Web App را برای درخواست‌های کلاینت ممکن می‌کند؛ امنیت نوشتن با توکن مخفی داخل POST body کنترل می‌شود.
4. Deploy و URL با پسوند `/exec` را کپی کنید.

توکن در URL قرار نمی‌گیرد و در بدنه HTTPS POST ارسال می‌شود. از ثبت payload در لاگ‌ها خودداری کنید. در صورت افشا، مقدار `SYNC_TOKEN` را در Script Properties و تمام کلاینت‌ها عوض کنید.

## ۴. تنظیم کلاینت‌ها

در Windows و Termux، متغیرهای محیطی یا فایل محلی `.env` را تنظیم کنید:

```dotenv
MYD_SYNC_ENDPOINT=https://script.google.com/macros/s/DEPLOYMENT_ID/exec
MYD_SYNC_TOKEN=YOUR_LONG_RANDOM_TOKEN
MYD_COLLECTOR=none
```

در GitHub → Settings → Secrets and variables → Actions همین دو مقدار را با نام‌های `MYD_SYNC_ENDPOINT` و `MYD_SYNC_TOKEN` به‌صورت Repository Secrets ثبت کنید.

## ۵. برگه‌ها

اولین درخواست معتبر، برگه‌های Chats، Messages، Ads، Contacts و SyncLog را ایجاد می‌کند. در نسخه فعلی، نوشتن پیام‌ها و upsert گفتگوها پیاده‌سازی شده؛ Ads و Contacts در نسخه‌های بعدی تکمیل می‌شوند.

## محدودیت نسخه فعلی

Collector دیوار هنوز آماده نیست. تا زمان تکمیل و اعتبارسنجی آن، هیچ پیام زنده‌ای از دیوار جمع‌آوری نمی‌شود. ابتدا باید قرارداد داده و احراز هویت برای سه محیط بررسی و سپس آداپتورهای Windows، Android/Termux و GitHub Actions اضافه شوند.
