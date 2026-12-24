# راه‌اندازی Google Sheets

این پروژه اکنون از Google Sheets API به‌صورت مستقیم و با OAuth 2.0 استفاده می‌کند.

دیگر نیازی به Google Apps Script، Web App، Script Properties، SYNC_TOKEN یا GitHub Actions برای انتقال داده نیست.

راهنمای کامل ساخت Google Cloud Project، فعال‌سازی Sheets API، ساخت OAuth Desktop Client، دریافت مجوز در Windows و Android/Termux و اجرای تست اتصال در سند زیر قرار دارد:

[راهنمای اتصال مستقیم به Google Sheets API](DIRECT_GOOGLE_SHEETS.md)

فرمان‌های اصلی:

```powershell
$env:MYD_GOOGLE_SPREADSHEET_ID = "SPREADSHEET_ID"
myd-chat-sync sheets-auth
myd-chat-sync sheets-check
myd-chat-sync import-dom --snapshot .\conversation-messages.json --output .\sync-batch.json --push
```

فایل‌های credentials.json و token.json محرمانه‌اند و نباید در Git ثبت شوند.
