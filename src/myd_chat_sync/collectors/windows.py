"""Authenticated Windows browser collector for Divar chat.

Uses an app-managed persistent Chromium profile. It does not read or copy the
user's personal Chrome profile directory.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from myd_chat_sync.divar_dom import dom_snapshot_to_batch
from myd_chat_sync.models import SyncBatch
from myd_chat_sync.queue import SQLiteMessageQueue

DIVAR_ORIGIN = "https://divar.ir"
CHAT_URL = f"{DIVAR_ORIGIN}/chat"
PROFILE_ROOT = Path.home() / ".myd-divar-chat-sync" / "profiles"
DEFAULT_DB = Path.home() / ".myd-divar-chat-sync" / "outbox.sqlite3"
_SAFE_PROFILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")


class BrowserCollectorError(RuntimeError):
    """Raised for browser, login, or DOM collection failures."""


def validate_profile_name(name: str) -> str:
    value = name.strip()
    if not _SAFE_PROFILE.fullmatch(value) or value in {".", ".."}:
        raise ValueError(
            "نام Profile فقط می‌تواند شامل حروف انگلیسی، عدد، نقطه، خط تیره "
            "و زیرخط باشد و باید با حرف یا عدد شروع شود."
        )
    return value


def list_profiles(root: Path = PROFILE_ROOT) -> list[str]:
    if not root.exists():
        return []
    return sorted(path.name for path in root.iterdir() if path.is_dir())


def create_profile(name: str, root: Path = PROFILE_ROOT) -> Path:
    safe = validate_profile_name(name)
    target = root / safe
    target.mkdir(parents=True, exist_ok=True)
    return target


def _safe_conversation_id(href: str) -> str | None:
    parsed = urlsplit(urljoin(DIVAR_ORIGIN, href))
    if parsed.netloc not in {"divar.ir", "www.divar.ir"}:
        return None
    path = parsed.path.rstrip("/")
    prefix = "/chat/"
    if not path.startswith(prefix):
        return None
    conversation_id = path[len(prefix):]
    if not conversation_id or "/" in conversation_id or conversation_id == "postchi":
        return None
    return conversation_id


class WindowsDivarCollector:
    def __init__(
        self,
        profile: str,
        *,
        profile_root: Path = PROFILE_ROOT,
        database: Path = DEFAULT_DB,
        headless: bool = False,
        login_timeout_seconds: int = 300,
        max_chats: int = 0,
        inbox_scroll_rounds: int = 100,
        history_scroll_rounds: int = 80,
        settle_ms: int = 350,
    ):
        self.profile = validate_profile_name(profile)
        self.profile_dir = create_profile(self.profile, profile_root)
        self.database = database
        self.headless = headless
        self.login_timeout_seconds = login_timeout_seconds
        self.max_chats = max_chats
        self.inbox_scroll_rounds = inbox_scroll_rounds
        self.history_scroll_rounds = history_scroll_rounds
        self.settle_ms = settle_ms

    @staticmethod
    def _message_snapshot(page) -> dict:
        return page.evaluate("""() => {
          const roots = [...document.querySelectorAll('[data-testid="message-root"]')];
          const messages = roots.map((root, index) => {
            const body = root.querySelector('[data-testid="message-body"]');
            const time = root.querySelector('.kt-message-info__text');
            if (!body) return null;
            const wrapper = root.closest('[data-indexincache]') || root;
            const peer = root.classList.contains('kt-message--peer') ||
              !!root.closest('.kt-message--peer');
            return {
              index,
              text: (body.innerText || body.textContent || '').trim(),
              time: (time?.innerText || time?.textContent || '').trim(),
              sender: peer ? 'peer' : 'self',
              message_id: root.getAttribute('data-message-id') || null,
              cache_index: wrapper.getAttribute('data-indexincache')
            };
          }).filter(Boolean);
          let scroller = document.querySelector('[data-testid="message-root"]')?.parentElement;
          while (scroller && scroller !== document.body) {
            const style = getComputedStyle(scroller);
            if (scroller.scrollHeight > scroller.clientHeight + 20 &&
                /(auto|scroll)/.test(style.overflowY)) break;
            scroller = scroller.parentElement;
          }
          if (scroller === document.body) scroller = null;
          return {
            conversation_id: location.pathname.split('/').filter(Boolean).at(-1),
            captured_at: new Date().toISOString(),
            messages,
            scroller: scroller ? {
              top: scroller.scrollTop,
              height: scroller.scrollHeight,
              client: scroller.clientHeight
            } : null
          };
        }""")

    def _wait_for_login(self, page) -> None:
        page.goto(CHAT_URL, wait_until="domcontentloaded")
        deadline = time.monotonic() + self.login_timeout_seconds
        while time.monotonic() < deadline:
            if page.locator("a[href*='/chat/']").count() > 0:
                return
            current = urlsplit(page.url)
            if (
                current.hostname in {"divar.ir", "www.divar.ir"}
                and current.path.rstrip("/") == "/chat"
                and page.locator("input[type='password']").count() == 0
            ):
                # A logged-in account can legitimately have an empty inbox.
                page.wait_for_timeout(2000)
                return
            page.wait_for_timeout(1000)
        raise BrowserCollectorError(
            "ورود به دیوار تأیید نشد. در پنجره بازشده وارد حساب شوید و دوباره اجرا کنید."
        )

    def _scan_inbox(self, page) -> list[dict[str, str]]:
        from playwright.sync_api import Error as PlaywrightError

        found: dict[str, dict[str, str]] = {}
        for _ in range(self.inbox_scroll_rounds):
            anchors = page.locator("a[href*='/chat/']")
            count = anchors.count()
            for index in range(count):
                anchor = anchors.nth(index)
                try:
                    href = anchor.get_attribute("href") or ""
                    chat_id = _safe_conversation_id(href)
                    if chat_id:
                        found.setdefault(chat_id, {
                            "conversation_id": chat_id,
                            "href": urljoin(DIVAR_ORIGIN, href),
                            "preview": " ".join((anchor.inner_text(timeout=1000) or "").split()),
                        })
                except PlaywrightError:
                    continue

            moved = page.evaluate("""() => {
              const anchor = document.querySelector("a[href*='/chat/']");
              if (!anchor) return false;
              let el = anchor.parentElement, target = null;
              while (el && el !== document.body) {
                const style = getComputedStyle(el);
                if (el.scrollHeight > el.clientHeight + 20 &&
                    /(auto|scroll)/.test(style.overflowY)) { target = el; break; }
                el = el.parentElement;
              }
              if (!target) return false;
              const before = target.scrollTop;
              target.scrollTop = Math.min(target.scrollTop + target.clientHeight * 0.8,
                                           target.scrollHeight);
              return target.scrollTop > before;
            }""")
            page.wait_for_timeout(self.settle_ms)
            if not moved:
                break

        conversations = list(found.values())
        if self.max_chats > 0:
            conversations = conversations[:self.max_chats]
        return conversations

    def _collect_conversation(self, page, conversation: dict[str, str]) -> SyncBatch:
        page.goto(conversation["href"], wait_until="domcontentloaded")
        page.locator("[data-testid='message-root']").first.wait_for(
            state="attached", timeout=20000
        )
        gathered: dict[tuple, dict] = {}
        stable_rounds = 0
        previous_height = -1

        for _ in range(self.history_scroll_rounds):
            snapshot = self._message_snapshot(page)
            occurrences = {}
            for item in snapshot["messages"]:
                if not item.get("text") or not item.get("time"):
                    continue
                fingerprint = (
                    item.get("sender"),
                    " ".join((item.get("text") or "").split()),
                    item.get("time"),
                )
                occurrence = occurrences.get(fingerprint, 0)
                occurrences[fingerprint] = occurrence + 1
                identity = (
                    ("native", item["message_id"]) if item.get("message_id")
                    else ("fallback", *fingerprint, occurrence)
                )
                gathered.setdefault(identity, item)

            metrics = snapshot.get("scroller")
            if not metrics:
                break
            height = metrics["height"]
            if height == previous_height:
                stable_rounds += 1
            else:
                stable_rounds = 0
            previous_height = height

            moved = page.evaluate("""() => {
              const root = document.querySelector('[data-testid="message-root"]');
              if (!root) return false;
              let el = root.parentElement, target = null;
              while (el && el !== document.body) {
                if (el.scrollHeight > el.clientHeight + 20 &&
                    /(auto|scroll)/.test(getComputedStyle(el).overflowY)) {
                  target = el; break;
                }
                el = el.parentElement;
              }
              if (!target) return false;
              const before = target.scrollTop;
              target.scrollTop = 0;
              return target.scrollTop !== before;
            }""")
            page.wait_for_timeout(self.settle_ms)
            if not moved and stable_rounds >= 2:
                break

        ordered = list(gathered.values())
        ordered.sort(key=lambda item: int(item.get("cache_index") or item.get("index") or 0))
        payload = {
            "conversation_id": conversation["conversation_id"],
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "messages": ordered,
        }
        return dom_snapshot_to_batch(payload, source="windows_playwright")

    def collect_once(self) -> tuple[SyncBatch, dict[str, int]]:
        try:
            from playwright.sync_api import Error as PlaywrightError
            from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise BrowserCollectorError(
                "Playwright نصب نیست؛ pip install -e '.[windows]' را اجرا کنید."
            ) from exc

        all_chats = []
        all_messages = []
        try:
            with sync_playwright() as playwright:
                browser_type = playwright.chromium
                context = browser_type.launch_persistent_context(
                    user_data_dir=str(self.profile_dir),
                    headless=self.headless,
                    viewport={"width": 1440, "height": 1000},
                    locale="fa-IR",
                    args=["--disable-blink-features=AutomationControlled"],
                )
                try:
                    page = context.pages[0] if context.pages else context.new_page()
                    self._wait_for_login(page)
                    conversations = self._scan_inbox(page)
                    if not conversations:
                        raise BrowserCollectorError(
                            "گفتگویی در DOM قابل مشاهده نبود؛ نشست، صفحه /chat و ساختار رابط را بررسی کنید."
                        )
                    for conversation in conversations:
                        try:
                            batch = self._collect_conversation(page, conversation)
                        except PlaywrightTimeoutError:
                            continue
                        all_chats.extend(batch.chats)
                        all_messages.extend(batch.messages)
                finally:
                    context.close()
    
        except PlaywrightError as exc:
            raise BrowserCollectorError(
                f"خطای مرورگر Playwright: {type(exc).__name__}"
            ) from exc
        result = SyncBatch(
            source="windows_playwright",
            run_id=f"windows-{int(time.time())}",
            chats=all_chats,
            messages=all_messages,
        )
        with SQLiteMessageQueue(self.database) as queue:
            inserted = queue.enqueue(result)
            counts = queue.counts()
        return result, {"chats_scanned": len(all_chats), "messages_seen": len(all_messages),
                        "messages_enqueued": inserted, **counts}
