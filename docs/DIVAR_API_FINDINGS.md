# یافته‌های فنی اتصال به API رسمی دیوار

تاریخ بررسی: 2026-12-24

## ۱. کشف شناسه گفتگوها از رابط رسمی /chat

گزارش ساختار صفحه‌ای که کاربر از `https://divar.ir/chat` تهیه کرده، این الگو را تأیید می‌کند:

- لینک هر گفتگو یک anchor با مسیر `/chat/{conversation_id}` است.
- شناسه‌ها فقط UUID نیستند؛ نمونه‌های کوتاه مانند `waI42N2O` نیز وجود دارند.
- چت پستچی با مسیر `/chat/postchi` باید از فهرست گفتگوهای عادی کنار گذاشته شود.
- فهرست در یک ناحیه اسکرول‌شونده/احتمالاً virtualized قرار دارد.
- فیلدهای `listingState.anchorCount` و `listingLinkCount` برای کشف گفتگوها مناسب نیستند؛ در گزارش واقعی صفر بودند، در حالی که گفتگوها در `controls` حضور داشتند.

ماژول `myd_chat_sync.divar_snapshot` شناسه‌ها را از `controls[].href` استخراج، تکراری‌ها را حذف و ترتیب مشاهده را حفظ می‌کند. این مرحله فقط کشف شناسه است و به‌معنای استخراج پیام‌ها نیست.

### اجرای کشف شناسه

```bash
myd-chat-sync discover --snapshot page-structure.json --output conversation_ids.json
```

برای پوشش کامل فهرست، گزارش باید پس از پیمایش ناحیه گفتگوها تهیه شود؛ یک snapshot از وضعیت فعلی الزاماً تمام چت‌های موجود را شامل نمی‌شود.

## ۲. دریافت جزئیات یک گفتگو از API رسمی Kenar

SDK رسمی Python دیوار (divar-ir/kenar-sdk-python) متد زیر را مستند کرده است:
- Method: GET
- Endpoint: /v1/open-platform/chat/conversations/{conversation_id}
- API Key permission: CHAT_READ_CONVERSATION
- OAuth scope: CHAT_CONVERSATION_READ.conversation_id

پاسخ شامل conversation و messages است. طبق مستند SDK، این endpoint پیام‌های متنی را به ترتیب صعودی برمی‌گرداند.

منابع:
- https://github.com/divar-ir/kenar-sdk-python/blob/main/docs/ChatAPIApi.md
- https://github.com/divar-ir/kenar-sdk-python/blob/main/docs/ChatapiGetConversationResponse.md
- https://github.com/divar-ir/kenar-sdk-python/blob/main/docs/ChatapiMessage.md
- https://github.com/divar-ir/kenar-sdk-python/blob/main/docs/ChatapiConversation.md

## ۳. دریافت پیام‌های جدید با Webhook

مستند رسمی Events از رویداد NEW_MESSAGE_ON_POST پشتیبانی می‌کند. برای ثبت subscription:
- API Key permission: EVENTS_REGISTER_SUBSCRIPTION
- OAuth scope برای آگهی مشخص: CHAT_POST_CONVERSATIONS_READ.post_token
- یا برای تمام گفتگوهای آگهی‌های کاربر در نقش آگهی‌گذار: CHAT_SUPPLIER_ALL_CONVERSATIONS_READ
- endpoint: POST /v1/open-platform/events/subscriptions

Webhook فقط پیام‌های جدید پس از ثبت subscription را پوشش می‌دهد و جایگزین backfill تاریخچه نیست.
منبع: https://divar-ir.github.io/kenar-docs/events/

## ۴. شکاف‌های باقی‌مانده

- snapshot فعلی فقط لینک‌های بارگذاری‌شده/قابل مشاهده در DOM را دارد؛ پیمایش کامل باید جداگانه اعتبارسنجی شود.
- برای دریافت متن پیام‌ها باید یک snapshot از صفحه جزئیات یک گفتگو یا دسترسی مجاز Kenar داشته باشیم.
- تا وقتی ساختار پیام‌ها و روش احراز هویت هر محیط بررسی نشده، Collector زنده فعال نمی‌شود.
- کلاینت‌های Windows و Android/Termux مستقیماً با OAuth 2.0 به Google Sheets API متصل می‌شوند؛ GitHub Actions در مسیر انتقال داده استفاده نمی‌شود.



## ۵. ساختار تأییدشده DOM صفحه گفتگوی بازشده

بررسی snapshot واقعی صفحه گفتگو، ساختار زیر را تأیید کرد:

- محدوده پیام‌ها: `.scroller.sdea29.sd859b` (کلاس‌های هش‌شده ممکن است در نسخه‌های بعدی تغییر کنند).
- ریشه هر پیام: `[data-testid="message-root"]`
- متن پیام: `[data-testid="message-body"]`
- ساعت نمایشی: `.kt-message-info__text`
- پیام طرف مقابل: ریشه دارای کلاس `kt-message--peer`
- پیام حساب جاری: ریشه فاقد کلاس `kt-message--peer`
- wrapper دارای `data-indexincache` ترتیب cache را نشان می‌دهد، نه شناسه پایدار پیام.

### قرارداد خروجی DOM

ابزار Console یک JSON با این فیلدها تولید می‌کند:

- `conversation_id`
- `captured_at`
- `messages[].text`
- `messages[].time`
- `messages[].sender` با مقادیر `peer` یا `self`
- `messages[].index` و `messages[].cache_index`

ماژول `myd_chat_sync.divar_dom` این ساختار را به `SyncBatch` مشترک تبدیل می‌کند. دستور:

```bash
myd-chat-sync import-dom --snapshot conversation-messages.json --output sync-batch.json
```

با افزودن `--push`، batch مستقیماً از همان دستگاه به Google Sheets API ارسال می‌شود. بدون این گزینه هیچ داده‌ای به Sheets ارسال نمی‌شود.

### محدودیت زمانی و dedup در DOM

ساعت DOM به‌صورت HH:mm نمایش داده می‌شود و در snapshot آزمایش‌شده تاریخ و timezone مستقل نداشت. برای جلوگیری از جعل زمان ارسال، فیلد `timestamp` در پیام‌های DOM برابر زمان ثبت snapshot است و `timestamp_quality=observed_at` دارد؛ ساعت اصلی در `display_time` نگهداری می‌شود.

اگر شناسه native پیام در خروجی آینده در دسترس باشد، برای dedup استفاده می‌شود. در غیر این صورت کلید fallback از conversation، sender، متن نرمال‌شده، ساعت نمایشی و occurrence پیام‌های کاملاً مشابه ساخته می‌شود. زمان و تاریخ capture عمداً وارد کلید نمی‌شوند تا واردسازی مجدد همان تاریخچه در روزهای بعد نیز به پیام تکراری منجر نشود. در نبود شناسه native، برخورد احتمالی برای پیام‌های یکسانی که در روزهای متفاوت دقیقاً در ساعت یکسان ارسال شده‌اند همچنان ممکن است؛ بنابراین این روش تضمین یکتایی مطلق ندارد. `index` و `cache_index` عمداً جزو هویت پیام نیستند، چون با بارگذاری تاریخچه و تغییر ترتیب DOM ممکن است عوض شوند.

این مرحله واردسازی یک snapshot گفتگو را فراهم می‌کند؛ هنوز پیمایش خودکار همه گفتگوها، بارگذاری کامل تاریخچه و اجرای Collector بدون مرورگر احراز هویت‌شده پیاده‌سازی نشده است.


## ۶. قرارداد ستون‌های Messages در اتصال مستقیم

کلاینت مستقیم هنگام نوشتن پیام، مقادیر را بر اساس نام سرستون نگاشت می‌کند؛ بنابراین ترتیب ستون‌های موجود حفظ می‌شود و ستون‌های جدیدِ تعریف‌شده در قرارداد به انتهای شیت افزوده می‌شوند. دو فیلد `display_time` و `timestamp_quality` نیز همراه هر پیام ذخیره می‌شوند. پیام فاقد `message_key`، `chat_id` یا `timestamp` به‌جای رد بی‌صدا، با خطای اعتبارسنجی متوقف می‌شود.

برای جلوگیری از ثبت تکراری، کلاینت کلیدهای موجود را پیش از درج batch می‌خواند و کلیدهای همان batch را نیز در همان اجرای پردازش‌شده نگه می‌دارد. این روش برای یک نویسنده هم‌زمان طراحی شده است؛ Google Sheets API قید یکتایی یا قفل توزیع‌شده برای چند دستگاه فراهم نمی‌کند.
