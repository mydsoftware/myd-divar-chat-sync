# یافته‌های فنی اتصال به API رسمی دیوار

تاریخ بررسی: 2026-12-24

## ۱. دریافت جزئیات یک گفتگو

SDK رسمی Python دیوار (divar-ir/kenar-sdk-python) متد زیر را مستند کرده است:
- Method: GET
- Endpoint: /v1/open-platform/chat/conversations/{conversation_id}
- API Key permission: CHAT_READ_CONVERSATION
- OAuth scope: CHAT_CONVERSATION_READ.conversation_id

پاسخ شامل conversation و messages است. مدل پیام شامل شناسه id، فرستنده، زمان sent_at، نوع، متن و داده‌های رسانه‌ای است. طبق مستند SDK، این endpoint فقط پیام‌های متنی را برمی‌گرداند و آن‌ها را به ترتیب صعودی مرتب می‌کند؛ جزئیات مکالمه/پیام‌ها تا زمان انقضای OAuth token برگردانده می‌شود.

منابع:
- https://github.com/divar-ir/kenar-sdk-python/blob/main/docs/ChatAPIApi.md
- https://github.com/divar-ir/kenar-sdk-python/blob/main/docs/ChatapiGetConversationResponse.md
- https://github.com/divar-ir/kenar-sdk-python/blob/main/docs/ChatapiMessage.md
- https://github.com/divar-ir/kenar-sdk-python/blob/main/docs/ChatapiConversation.md

## ۲. دریافت پیام‌های جدید با Webhook

مستند رسمی Events از رویداد NEW_MESSAGE_ON_POST پشتیبانی می‌کند. برای ثبت subscription:
- API Key permission: EVENTS_REGISTER_SUBSCRIPTION
- OAuth scope برای آگهی مشخص: CHAT_POST_CONVERSATIONS_READ.post_token
- یا برای تمام گفتگوهای آگهی‌های کاربر در نقش آگهی‌گذار: CHAT_SUPPLIER_ALL_CONVERSATIONS_READ
- endpoint: POST /v1/open-platform/events/subscriptions

Payload رویداد شامل new_message.id، new_message.conversation.id، conversation.post_token، sender.side، sent_at و text است. دیوار به Webhook ثبت‌شده در پنل کنار درخواست POST می‌فرستد و اصالت درخواست باید با هدر Authorization/identification key بررسی شود.

منبع: https://divar-ir.github.io/kenar-docs/events/

## ۳. شکاف مهم: فهرست گفتگوها

در API surface مستندشده SDK فعلی، endpoint دریافت جزئیات گفتگو با conversation_id وجود دارد؛ اما endpoint فهرست‌کردن تمام conversation IDهای حساب در فهرست Chat API آن SDK دیده نمی‌شود.

بنابراین:
- API دریافت جزئیات برای گفتگوهایی که شناسه‌شان را داریم قابل استفاده است، مشروط به مجوز واقعی.
- Webhook برای جمع‌آوری پیام‌های جدید پس از ثبت subscription مناسب است؛ تاریخچه قبل از subscription را backfill نمی‌کند.
- برای آرشیو اولیه تمام گفتگوهای موجود، باید روش رسمی/مجاز کشف conversation IDها در کنار دیوار بررسی شود یا از رابط قابل مشاهده حساب کاربر به‌عنوان منبع فهرست گفتگوها استفاده شود. هیچ endpoint حدسی نباید فراخوانی شود.

## ۴. نتیجه معماری

مسیر پیشنهادی دو مرحله‌ای است:
1. Backfill: کشف conversation IDهای موجود از منبعی که کاربر مجاز به مشاهده آن است؛ سپس دریافت جزئیات هر گفتگو از API رسمی در صورت داشتن scope.
2. Continuous sync: دریافت رویدادهای NEW_MESSAGE از Webhook برای گفتگوهای تحت پوشش؛ در کنار اجرای دوره‌ای کلاینت‌ها برای بازیابی رویدادهای ازدست‌رفته و همسان‌سازی مجدد.

برای اینکه هر سه کلاینت Windows، Android/Termux و GitHub Actions مستقل باشند، توکن/مجوز هر محیط باید به‌صورت امن قابل دسترس باشد. Webhook دیوار نیز یک ورودی server-side جداگانه است و نباید با اجرای دوره‌ای GitHub Actions اشتباه گرفته شود.

## ۵. موارد نیازمند اعتبارسنجی پیش از Collector

- آیا حساب کاربر در پنل کنار ثبت‌نام و مجوز لازم را می‌تواند دریافت کند؟
- آیا دسترسی CHAT_CONVERSATION_READ برای گفتگوهای موردنظر کاربر قابل اخذ است؟
- چگونه conversation IDهای تمام چت‌های موجود از رابط رسمی قابل کشف هستند؟
- آیا OAuth consent می‌تواند scopeهای لازم را به اپلیکیشن بدهد؟
- آیا refresh token و token rotation در هر سه محیط قابل مدیریت امن است؟
- برای Webhook، endpoint عمومی HTTPS با بررسی دقیق identification key لازم است؛ Apps Script به‌تنهایی نباید فرض شود که امکان خواندن Authorization header ورودی را دارد.

تا پاسخ این موارد مشخص نشود، ادعای استخراج همه چت‌های تاریخی یا فعال بودن sync زنده صحیح نیست.