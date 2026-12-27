# گزارش ممیزی فاز اول — MYD Divar Chat Manager (Android)

تاریخ ممیزی: 2026-12-27  
مخزن مبنا: `mydsoftware/myd-divar-chat-sync`  
شاخه مبنا: `main`  
Commit مبنا: `975d3b036296aaa2de2b2b0448caa86a18dd79eb`

## 1. نتیجه اجرایی

مخزن فعلی هسته مناسبی برای استفاده مجدد دارد: مدل‌های Pydantic، تبدیل خروجی DOM به قرارداد `SyncBatch`، کشف شناسه گفتگو و تولید کلید dedup پیاده‌سازی شده‌اند. با این حال محصول فعلی هنوز رابط وب محلی، پایگاه داده محلی، اجرای خودکار Collector و پیمایش کامل گفتگوها را ندارد.

نسخه Android باید روی Termux اجرا شود و رابط وب از طریق مرورگر همان گوشی و فقط روی `127.0.0.1` در دسترس باشد. داده خام و پایگاه داده باید در فضای خصوصی Termux نگهداری شوند؛ نه در Git و نه در فضای عمومی اشتراکی Android.

## 2. وضعیت مخزن و CI

- Repository: عمومی و قابل دسترسی.
- Default branch: `main`.
- دسترسی حساب متصل: `admin/maintain/push/pull`.
- آخرین Commit بررسی‌شده: `975d3b036296aaa2de2b2b0448caa86a18dd79eb`.
- آخرین اجرای CI بررسی‌شده: run `52113659198` در تاریخ 2026-12-27.
- Job با نام `quality`: موفق؛ مراحل Install، Test و Lint همگی موفق.
- Job با نام `sync`: رد شده (skipped)، زیرا در Workflow شرط `if: false` دارد.
- فایل‌های داده واقعی در مخزن نیستند؛ `.gitignore` عمداً فایل‌های `conversation-*.json`، `sync-batch*.json`، `conversation_ids.json` و snapshotهای محلی را مستثنا می‌کند. این سیاست باید حفظ شود.

بنابراین موفقیت CI فقط کیفیت کد و تست‌های خودکار را تأیید می‌کند؛ اجرای زنده استخراج دیوار یا Sync را تأیید نمی‌کند.

## 3. کدهای قابل استفاده مجدد

| فایل | مسئولیت | ارزیابی |
|---|---|---|
| `src/myd_chat_sync/models.py` | قراردادهای `ChatRecord`، `MessageRecord` و `SyncBatch` با Pydantic | قابل استفاده مجدد |
| `src/myd_chat_sync/divar_dom.py` | تبدیل خروجی DOM یک گفتگو به SyncBatch | قابل استفاده مجدد؛ نیازمند آزمون با فایل خام واقعی |
| `src/myd_chat_sync/divar_snapshot.py` | استخراج شناسه گفتگو از `controls[].href` | قابل استفاده مجدد؛ snapshot کامل تضمین نشده |
| `src/myd_chat_sync/identity.py` | ساخت شناسه پایدار پیام با اولویت شناسه native | قابل استفاده مجدد |
| `src/myd_chat_sync/normalization.py` | تبدیل پاسخ Kenar به مدل مشترک | مسیر بالقوه برای API رسمی، مشروط به مجوز |
| `src/myd_chat_sync/cli.py` | فرمان‌های `discover` و `import-dom` | مناسب برای import؛ فاقد فرمان اجرای وب‌اپ |
| `src/myd_chat_sync/gateway.py` | ارسال به Google Apps Script | خارج از مسیر اصلی نسخه Local؛ نباید برای اجرای روزمره لازم باشد |

## 4. قرارداد JSON که از شواهد موجود قابل اثبات است

### 4.1 ورودی خام DOM برای یک گفتگو

ساختار ورودی مورد انتظار تابع `dom_snapshot_to_batch`:

- ریشه: JSON object
- `conversation_id`: شناسه گفتگو، الزامی
- `captured_at`: زمان ISO-8601 همراه timezone، الزامی
- `total_messages`: در نمونه تست وجود دارد، اما تابع فعلی آن را مصرف یا اعتبارسنجی نمی‌کند.
- `messages`: آرایه پیام‌ها، الزامی
  - `text`: متن پیام
  - `time`: ساعت نمایشی، الزامی و معمولاً HH:mm
  - `sender`: فقط `peer` یا `self`
  - `message_id` یا `id`: شناسه native اختیاری
  - `index`: اندیس DOM، فقط برای ردیابی منبع
  - `cache_index`: اندیس cache، شناسه پایدار پیام نیست

### 4.2 خروجی SyncBatch

ساختار سطح بالا:

- `schema_version`
- `source`
- `run_id`
- `chats[]`
- `messages[]`
- `started_at`

فیلدهای شناخته‌شده در پیام خروجی:

- `chat_id`
- `message_id`
- `message_key`
- `ad_id`
- `sender_id`
- `sender_name`
- `direction`
- `text`
- `timestamp`
- `attachment`
- `identity_quality`
- `display_time`
- `source_index`
- `cache_index`
- `timestamp_quality`

### 4.3 نمونه محلی قبلی

بر اساس گزارش اجرای قبلی کاربر در 2026-12-24، فایل محلی `sync-batch.json` شامل یک گفتگو و ۱۲ پیام بود:

- کل پیام‌ها: ۱۲
- کلیدهای یکتا: ۱۲
- تکراری: صفر
- پیام‌های `peer`: هفت
- پیام‌های `self`: پنج
- متن خالی: صفر
- تمام پیام‌ها دارای `timestamp_quality=observed_at` بودند.

**محدودیت شواهد:** بایت‌های فایل اصلی `D:\myd-divar-chat-sync\conversation-messages.json` و `sync-batch.json` در مخزن Git نیستند و در محیط ممیزی فعلی نیز به‌صورت فایل پیوست قابل خواندن نبودند. بنابراین این گزارش، schema و آمار ثبت‌شده قبلی را مستند می‌کند؛ ادعا نمی‌کند فایل خام فعلی را دوباره parse کرده است. پیش از تثبیت قرارداد نهایی و ساخت migration، باید همان JSON واقعی از Termux یا به‌صورت فایل پیوست دریافت و با parser اجرا شود.

## 5. ریسک‌ها و شکاف‌های فنی

1. **زمان پیام DOM:** ساعت نمایشی به‌تنهایی تاریخ و timezone ندارد. در کد فعلی `timestamp` زمان capture است، نه زمان واقعی ارسال. UI نباید این دو را یکی نشان دهد.
2. **هویت پیام fallback:** وقتی شناسه native وجود ندارد، کلید deterministic بر اساس گفتگو، فرستنده، متن نرمال‌شده، ساعت نمایشی و occurrence ساخته می‌شود؛ یکتایی مطلق تضمین‌شده نیست.
3. **شناسه‌های DOM:** `index` و `cache_index` شناسه پیام نیستند و نباید کلید اصلی دیتابیس شوند.
4. **پوشش گفتگوها:** فهرست دیوار virtualized/scrollable است؛ یک snapshot الزاماً تمام گفتگوها را پوشش نمی‌دهد.
5. **پوشش تاریخچه:** Collector خودکار برای پیمایش همه گفتگوها و بارگذاری کامل پیام‌های قدیمی هنوز وجود ندارد.
6. **اطلاعات تماس/آگهی:** `contact_name` و `ad_id` در مدل قابل پشتیبانی‌اند، اما خروجی DOM نمونه فعلی این اطلاعات را به‌طور کامل پر نمی‌کند.
7. **پیوست‌ها:** مدل فعلی `attachment` را به‌صورت یک رشته اختیاری تعریف کرده؛ برای چند پیوست و metadata فایل باید پس از مشاهده داده واقعی schema توسعه یابد.
8. **Collector در Android:** وابستگی Playwright Python را نباید در Termux مفروض بگیریم. مستندات رسمی Playwright، Linuxهای مشخصی را برای Python پشتیبانی می‌کنند و Termux/Android را در فهرست سیستم‌عامل‌های پشتیبانی‌شده نمی‌آورند. نسخه اول باید Collector را پشت interface مستقل نگه دارد؛ ابتدا import JSON و سپس مسیر جمع‌آوری سازگار با Android و مجاز بودن روش آن جداگانه اثبات شود.
9. **حریم خصوصی:** مخزن عمومی است؛ هیچ مکالمه، شماره تماس، cookie، storage state، token یا پایگاه داده واقعی نباید commit شود.

## 6. تصمیم معماری برای فازهای بعد

- هسته موجود `myd_chat_sync` حفظ و به‌عنوان لایه domain/import استفاده شود.
- اپلیکیشن محلی با FastAPI و رابط HTML/CSS/JavaScript ساخته شود.
- SQLite مرجع عملیاتی محلی برای جستجو و نمایش باشد؛ JSON خام به‌عنوان منبع import/archive حفظ شود.
- مسیر داده: Raw JSON → Validation/Normalization → SyncBatch → SQLite UPSERT.
- کلید یکتای پیام: `message_key`؛ کلید گفتگو: `chat_id`.
- عملیات import باید تراکنشی و idempotent باشد.
- Backend فقط روی `127.0.0.1` bind شود؛ برای APIهای تغییردهنده، CSRF/origin check و توکن محلی یا کنترل معادل اعمال شود.
- داده‌ها در مسیر خصوصی مانند `$HOME/.myd/divar-chat-manager/` نگهداری شوند، نه در `/sdcard`.
- شروع فازهای بعد با تست واقعی روی Termux و فایل JSON واقعی انجام شود.
- Google Sheets و GitHub Actions در مسیر اصلی Local اختیاری‌اند و برای اجرای روزمره لازم نیستند.

## 7. نتیجه فاز اول

**وضعیت: ممیزی مخزن و کد انجام شد؛ ممیزی byte-level فایل JSON واقعی به دلیل در دسترس نبودن فایل انجام‌نشده باقی است.**

برای بستن کامل این مورد، فایل `conversation-messages.json` یا `sync-batch.json` باید در محیط Termux به اشتراک گذاشته/ارسال شود. داده حساس را در مخزن عمومی قرار ندهید. تا پیش از آن، مدل داده بر اساس کد، تست‌ها و آمار اجرای قبلی مستند شده، اما قرارداد نهایی با فایل خام واقعی تطبیق قطعی نشده است.

## 8. منابع فنی

- Playwright Python system requirements: https://playwright.dev/python/docs/intro
- Playwright Android automation API (experimental, Node.js/ADB based): https://playwright.dev/docs/api/class-android
- Termux storage and private environment notes: https://github.com/termux/termux-packages/wiki/Termux-execution-environment


## 9. تکمیل جستجوی تمام شاخه‌ها و تاریخچه GitHub (2026-12-27)

تمام شاخه‌های قابل مشاهده مخزن با Git Trees API و فایل‌های هر شاخه بررسی شدند:

| شاخه | وضعیت | نتیجه جستجوی داده واقعی |
|---|---|---|
| `main` | شاخه اصلی | هیچ فایل JSON مکالمه/خروجی استخراج وجود ندارد |
| `feature/direct-google-sheets-api` | شاخه توسعه اتصال مستقیم و Collector ویندوز | هیچ فایل JSON مکالمه/خروجی استخراج وجود ندارد |
| `feature/android-chat-manager-phase1-audit` | شاخه همین ممیزی | فقط مستندات ممیزی؛ داده واقعی ندارد |

جستجوی تاریخچه فایل با مسیرهای زیر نیز هیچ commitی برنگرداند؛ یعنی این فایل‌ها در تاریخچه قابل جستجوی Git مخزن ثبت نشده‌اند:

- `conversation-messages.json`
- `sync-batch.json`
- `conversation_ids.json`
- `data/conversation-messages.json`
- `exports/conversation-messages.json`

فایل `.gitignore` در شاخه‌ها صریحاً snapshotها و خروجی‌های محلی حاوی داده شخصی را نادیده می‌گیرد. بنابراین نبودن آن‌ها در GitHub با سیاست امنیتی مخزن سازگار است.

Actions artifacts نیز در زمان بررسی صفر مورد داشتند؛ در نتیجه JSON از artifactهای ذخیره‌شده Workflow نیز قابل بازیابی نبود.

### یافته مهم شاخه توسعه

شاخه `feature/direct-google-sheets-api` نسبت به `main` کد بیشتری دارد:
- `src/myd_chat_sync/collectors/base.py`: قرارداد مستقل Collector
- `src/myd_chat_sync/collectors/windows.py`: Collector ویندوز با Playwright، پروفایل persistent و پیمایش inbox/history
- `src/myd_chat_sync/queue.py`: صف محلی SQLite و outbox
- `docs/WINDOWS_AUTO_COLLECTOR.md`: راهنمای اجرای Collector ویندوز
- `docs/SHARED_CORE_CONTRACT.md`: قرارداد مشترک بین پلتفرم‌ها

README همین شاخه تصریح می‌کند که Android Native در نقشه راه آن، Kotlin/WebView است و Termux روش هدف نهایی آن شاخه نیست. این با تصمیم فعلی کاربر برای نسخه Python/Termux یکسان نیست؛ بنابراین می‌توانیم قرارداد مشترک و منطق هسته را استفاده کنیم، اما باید سازگاری runtime اندروید را جداگانه طراحی و اثبات کنیم.

### نتیجه نهایی جستجو

**فایل JSON واقعی در هیچ‌یک از سه شاخه، تاریخچه فایل‌های GitHub یا Actions artifacts پیدا نشد.** داده محلی کاربر ظاهراً هرگز commit نشده و از GitHub قابل بازیابی نیست. هیچ فایل نمونه یا داده ساختگی به‌عنوان داده واقعی جایگزین نشده است.
