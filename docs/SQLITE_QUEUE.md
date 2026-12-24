# صف پایدار پیام‌ها (SQLite)

## هدف و مرز مسئولیت

هر دستگاه یک صف محلی SQLite دارد. این صف پیام‌ها را با کلید یکتای `message_key`
به‌صورت idempotent ذخیره می‌کند و تحویل آن‌ها به writer را تا زمان موفقیت یا
رسیدن به سقف تلاش‌ها مدیریت می‌کند. این صف جایگزین هماهنگ‌کننده بین دستگاه‌ها
نیست و به‌تنهایی تضمین نمی‌کند دو دستگاه هم‌زمان در یک Google Sheet ننویسند.

## قرارداد وضعیت

- `pending`: آماده ارسال یا در انتظار پایان lease / زمان Retry
- `synced`: مقصد، پیام را پذیرفته و writer نتیجه را ثبت کرده است
- `failed`: تعداد تلاش‌ها به `max_attempts` رسیده؛ نیازمند بررسی یا Retry دستی

Claim وضعیت را تغییر نمی‌دهد؛ یک lease موقت به ردیف می‌دهد. اگر برنامه هنگام
ارسال متوقف شود، پس از انقضای lease پیام دوباره قابل Claim خواهد بود.

## استفاده

```python
from myd_chat_sync.queue import SQLiteMessageQueue

with SQLiteMessageQueue("data/outbox.sqlite3") as queue:
    inserted = queue.enqueue(sync_batch)
    claimed = queue.claim_pending(limit=50, lease_seconds=120)
    for item in claimed:
        try:
            # writer باید پیام را به مقصد تحویل دهد.
            deliver(item.message)
        except Exception as exc:
            queue.mark_failed(item.message.message_key, item.lease_token, str(exc))
        else:
            queue.mark_synced(item.message.message_key, item.lease_token)
```

برای سیاست Retry پیش‌فرض، تأخیر نمایی از ۲ ثانیه شروع و در ۳۶۰۰ ثانیه سقف‌گذاری
می‌شود. پس از ۸ تلاش ناموفق وضعیت به `failed` تغییر می‌کند. مقادیر قابل تنظیم‌اند.

## تراکنش و بازیابی

- درج پیام‌ها با کلید اصلی `message_key` و `INSERT OR IGNORE` انجام می‌شود.
- claim با یک توکن تصادفی و تراکنش SQLite ثبت می‌شود.
- فقط دارنده lease جاری مجاز به ثبت موفقیت/شکست است؛ پاسخ دیررس worker قدیمی رد می‌شود.
- lease منقضی‌شده بدون حذف داده یا اسکریپت تعمیر دوباره قابل دریافت است.
- فایل‌های دیسکی از WAL و `synchronous=FULL` استفاده می‌کنند.
- نسخه schema با `PRAGMA user_version` کنترل می‌شود؛ دیتابیس با نسخه جدیدتر از
  کد، به‌صورت خاموش downgrade نمی‌شود.

## امنیت و نگهداری

فایل SQLite شامل متن پیام‌هاست؛ آن را در Git، پوشه عمومی یا فضای ابری بدون رمزنگاری
قرار ندهید. دسترسی فایل باید به حساب کاربر محدود شود و در نسخه‌های بعدی برای
داده‌های حساس، رمزنگاری at-rest و سیاست retention بررسی شود. توکن OAuth در این
دیتابیس ذخیره نمی‌شود.

## محدودیت هماهنگی چند دستگاه

SQLite محلی هر دستگاه مستقل است. lease فقط بین workerهایی که به همان فایل دیتابیس
دسترسی دارند هماهنگی ایجاد می‌کند؛ lease محلی، قفل توزیع‌شده بین Windows و Android
نیست. در شروع، یک writer مشخص باید مسئول نوشتن Google Sheets باشد.
