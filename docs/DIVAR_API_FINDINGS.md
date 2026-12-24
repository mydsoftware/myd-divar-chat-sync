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
- سه محیط Windows، Android/Termux و GitHub Actions باید مستقل بمانند و هرکدام به‌صورت امن به Gateway مشترک Sheets متصل شوند.
- GitHub Actions نشست مرورگر محلی را به ارث نمی‌برد؛ باید روش credential مستقل و امن برای آن تعریف شود.

