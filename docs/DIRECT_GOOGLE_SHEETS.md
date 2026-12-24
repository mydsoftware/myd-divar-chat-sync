# راهنمای اتصال مستقیم به Google Sheets API

این پروژه مستقیماً از Google Sheets API استفاده می‌کند. Apps Script، Web App، Gateway میزبانی‌شده و GitHub Actions برای انتقال داده لازم نیستند.

## ۱. ساخت Google Cloud Project

1. به Google Cloud Console بروید و یک پروژه بسازید یا پروژه موجود را انتخاب کنید.
2. از بخش APIs & Services → Library، سرویس **Google Sheets API** را فعال کنید.
3. بخش Google Auth Platform / OAuth consent screen را باز کنید.
4. نوع کاربری را متناسب با حساب انتخاب کنید. برای حساب Gmail شخصی معمولاً External است.
5. ایمیل حساب Google خود را در فهرست Test users اضافه کنید، اگر برنامه در حالت Testing است.
6. از بخش Clients یک OAuth Client ID از نوع **Desktop app** بسازید.
7. فایل JSON کلاینت را دانلود و در ریشه پروژه با نام `credentials.json` ذخیره کنید.

این فایل، تنظیمات OAuth Client است؛ با Access Token یا Refresh Token تفاوت دارد. آن را در مخزن عمومی قرار ندهید.

## ۲. تنظیم شناسه Spreadsheet

شناسه فایل از URL Google Sheets استخراج می‌شود:

```
https://docs.google.com/spreadsheets/d/SPREADSHEET_ID/edit
```

در PowerShell:

```powershell
$env:MYD_GOOGLE_SPREADSHEET_ID = "SPREADSHEET_ID"
```

در Termux:

```bash
export MYD_GOOGLE_SPREADSHEET_ID="SPREADSHEET_ID"
```

## ۳. نصب و احراز هویت در Windows

```powershell
python -m pip install -e .
myd-chat-sync sheets-auth
myd-chat-sync sheets-check
```

در اولین اجرا مرورگر پیش‌فرض باز می‌شود. با همان حسابی وارد شوید که به Spreadsheet دسترسی دارد و مجوز Google Sheets را تأیید کنید. پس از callback موفق، فایل `token.json` ایجاد می‌شود.

## ۴. احراز هویت در Android / Termux

همان OAuth Desktop client JSON را با انتقال امن به Termux کپی کنید؛ برای نمونه در مسیر پروژه `credentials.json`.

```bash
export MYD_GOOGLE_SPREADSHEET_ID="SPREADSHEET_ID"
export MYD_GOOGLE_OPEN_BROWSER=0
myd-chat-sync sheets-auth
```

برنامه یک URL چاپ می‌کند. آن را در مرورگر همان گوشی باز کنید. چون OAuth loopback روی دستگاه اجرا می‌شود، پس از تأیید باید مرورگر به callback محلی Termux برگردد. سپس:

```bash
myd-chat-sync sheets-check
```

هر دستگاه باید OAuth خودش را انجام دهد و توکن محلی مستقل داشته باشد. فایل `token.json` را بین دستگاه‌ها جابه‌جا نکنید.

## ۵. ارسال داده

ابتدا بدون `--push` خروجی را بسازید و بررسی کنید:

```powershell
myd-chat-sync import-dom --snapshot .\conversation-messages.json --output .\sync-batch.json
```

پس از موفقیت `sheets-check`:

```powershell
myd-chat-sync import-dom --snapshot .\conversation-messages.json --output .\sync-batch.json --push
```

## ۶. امنیت و محدودیت عملیاتی

- OAuth scope استفاده‌شده `https://www.googleapis.com/auth/spreadsheets` است.
- فایل‌های `credentials.json` و `token.json` نباید commit، آپلود عمومی یا در پیام‌رسان ارسال شوند.
- در صورت افشای توکن، دسترسی برنامه را از Google Account → Security → Third-party access لغو و احراز هویت را دوباره انجام دهید.
- اگر OAuth consent screen در حالت Testing باشد، Refresh Token برای برخی scopeها ممکن است پس از ۷ روز منقضی شود؛ برای استفاده پایدار، وضعیت Publishing و الزامات تأیید OAuth را در Google Cloud Console بررسی کنید.
- Google Sheets API قید یکتایی برای message_key ارائه نمی‌کند. این پیاده‌سازی dedup را با خواندن کلیدهای موجود و سپس نوشتن انجام می‌دهد؛ پس فقط یک دستگاه/فرآیند باید هم‌زمان بنویسد. برای چند نویسنده هم‌زمان، یک دیتابیس با unique constraint یا سرویس هماهنگ‌کننده لازم است.
- اولین اجرای sync، شیت‌های لازم را ایجاد و Headerهای مفقود را به انتهای ردیف اول اضافه می‌کند؛ داده و ترتیب ستون‌های موجود حفظ می‌شود.
