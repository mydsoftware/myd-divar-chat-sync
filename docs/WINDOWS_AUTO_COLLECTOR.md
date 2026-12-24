# Windows Auto Collector

## وضعیت و طراحی

Collector ویندوز از Python + Playwright Chromium با Persistent Context استفاده می‌کند.
برای هر حساب دیوار یک Profile مستقل در مسیر زیر ساخته می‌شود:

`%USERPROFILE%\.myd-divar-chat-sync\profiles\<profile-name>`

این مسیر یک پروفایل اختصاصی برنامه است؛ پروفایل اصلی Chrome کاربر کپی یا دست‌کاری نمی‌شود.
اولین اجرا پنجره مرورگر را باز می‌کند تا کاربر شخصاً وارد حساب دیوار شود. نشست در اجرای
بعدی همان Profile باقی می‌ماند.

## نصب

در PowerShell:

```powershell
git pull
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[windows,dev]"
python -m playwright install chromium
```

## مدیریت Profile

```powershell
myd-chat-sync profiles
myd-chat-sync profiles --create personal
myd-chat-sync profiles --create business
```

هر Profile به یک حساب/نشست مستقل دیوار تعلق دارد. یک Profile را هم‌زمان در دو اجرای
Collector باز نکنید.

## جمع‌آوری یک‌باره

```powershell
myd-chat-sync collect-windows --profile personal
```

پارامترهای مهم:

- `--max-chats 20`: محدودکردن تعداد گفتگوها برای اجرای آزمایشی؛ صفر یعنی همه.
- `--inbox-scroll-rounds 100`: سقف پیمایش فهرست مجازی گفتگوها.
- `--history-scroll-rounds 80`: سقف تلاش برای بارگذاری تاریخچه هر گفتگو.
- `--database PATH`: مسیر صف SQLite؛ پیش‌فرض در پوشه داده کاربر.
- `--headless`: فقط برای نشست از قبل احراز هویت‌شده؛ پیش‌فرض مرورگر قابل مشاهده است.
- `--sync`: ارسال صف به Google Sheets با OAuth همین دستگاه؛ فقط روی دستگاه تعیین‌شده به‌عنوان writer استفاده شود.

## جمع‌آوری دوره‌ای

```powershell
myd-chat-sync collect-windows --profile personal --watch --interval 60
```

در حالت watch، هر دور یک مرور کامل از فهرست قابل پیمایش انجام می‌شود. صف SQLite جلوی
ورود دوباره message_keyهای قبلی را می‌گیرد. اجرای دائمی نیازمند روشن‌بودن ویندوز و
فعال‌بودن نشست است.

## نکات فنی و محدودیت‌ها

- Collector فقط از رابط وب احراز هویت‌شده‌ای استفاده می‌کند که کاربر در آن وارد شده است.
- گفتگوهای پستچی با مسیر `/chat/postchi` کنار گذاشته می‌شوند.
- فهرست گفتگوها و تاریخچه پیام‌ها ممکن است virtualized باشند؛ Collector با پیمایش
  scroll container تلاش می‌کند داده‌های بیشتری بارگذاری کند. سقف round جایگزین
  تأیید تجربی پوشش کامل نیست.
- کلاس‌های هش‌شده CSS مبنای اصلی انتخاب پیام نیستند؛ از testidهای مشاهده‌شده استفاده
  می‌شود. ساعت DOM فقط زمان نمایشی است؛ timestamp ذخیره‌شده زمان مشاهده (capture) است.
- اگر شناسه native پیام در DOM موجود نباشد، کلید fallback دارای احتمال برخورد است؛
  مقدار identity_quality این محدودیت را نشان می‌دهد.
- این نسخه اجرای زنده روی حساب واقعی دیوار و صحت پوشش تمام تاریخچه را هنوز تأیید نکرده است.
- صف محلی هر دستگاه مستقل است. فقط یک Windows/فرآیند باید writer گوگل‌شیت باشد؛
  اجرای هم‌زمان writer در دستگاه دیگر تضمین یکتایی ندارد.
