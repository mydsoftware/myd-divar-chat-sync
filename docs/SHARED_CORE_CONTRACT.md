# قرارداد مشترک هسته MYD Divar Chat Sync

## نسخه‌بندی

هر payload از نوع `SyncBatch` دارای `schema_version`، `source`، `run_id`،
`started_at`، `chats` و `messages` است. مقدار فعلی schema برابر 1 است.
تغییر ناسازگار در نام/نوع فیلدها باید با افزایش schema و migration همراه شود.

## قواعد هویت پیام

- `message_key` کلید idempotency سراسری در صف و مقصد است و نباید از زمان اجرای
  برنامه یا شناسه تصادفی هر capture ساخته شود.
- `message_id` شناسه بومی سایت است، اگر DOM یا منبع معتبر آن را ارائه کند.
- در نبود شناسه بومی، collector باید یک کلید fallback پایدار و مستند بسازد.
  کیفیت هویت در `identity_quality` ثبت می‌شود؛ مقدار fallback نباید به‌عنوان
  شناسه بومی جا زده شود.
- `chat_id` برای جداسازی گفتگو الزامی است.
- `timestamp` باید ISO-8601 و timezone-aware باشد؛ زمان مشاهده‌شده در زمان capture
  نباید به‌عنوان زمان واقعی ارسال پیام تفسیر شود. کیفیت زمان باید در metadata /
  فیلدهای توسعه‌یافته صریح باشد.

## صف و تحویل

پیام معتبر ابتدا در SQLite محلی درج می‌شود. کلید تکراری در همان صف دوباره درج
نمی‌شود. writer پیام‌های pending را با lease دریافت می‌کند و پس از تأیید مقصد
آن‌ها را synced می‌کند. خطاها با backoff نمایی retry می‌شوند.

## مرز پلتفرم

قرارداد داده مستقل از Windows/Python و Android/Kotlin است. پیاده‌سازی Android باید
همین فیلدها، semantics کلیدها، وضعیت‌ها و قواعد UTC را حفظ کند؛ مدل Kotlin نباید
قرارداد JSON متفاوتی ایجاد کند.

## هماهنگی writer

SQLite محلی جایگزین distributed lock نیست. تا زمان افزودن هماهنگ‌کننده مشترک،
تنها یک writer فعال برای Spreadsheet مجاز است. Collectorهای دیگر باید داده را
به صف/مسیر تحویل writer منتخب برسانند.


## Windows Collector

پیاده‌سازی Windows از Playwright Persistent Context و Profileهای مستقل برنامه استفاده می‌کند. مسیر Profileها زیر پوشه داده کاربر است و Profile اصلی Chrome کاربر کپی یا دست‌کاری نمی‌شود. Collector پیام‌های مشاهده‌شده را به قرارداد `SyncBatch` تبدیل و در SQLite Outbox درج می‌کند. ساعت نمایشی DOM زمان واقعی ارسال نیست و `timestamp_quality=observed_at` حفظ می‌شود. در صورت نبود شناسه بومی، کلید fallback دارای محدودیت احتمال برخورد است.

برای راه‌اندازی، فرمان‌های `profiles` و `collect-windows` و گزینه‌های آن‌ها در `docs/WINDOWS_AUTO_COLLECTOR.md` مستند شده‌اند. ارسال صف با `--sync` فقط برای Windows منتخب به‌عنوان writer مجاز است.
