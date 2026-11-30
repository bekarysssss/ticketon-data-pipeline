"""Evidence experiment: what does JavaScript change on Ticketon?

Measured facts only (no assumptions). For a listing page and an event page it records:
  1. plain HTTP client (urllib, redirects NOT followed): status + Location header
  2. Chromium with JavaScript DISABLED vs ENABLED: event links, JSON-LD presence,
     requests to Cloudflare's JS challenge, cookies set
  3. A real interactive element ("Показать ещё" on the event page): does clicking it work
     with JS disabled / enabled?
Result -> reports/js_evidence.json, screenshots -> docs/screenshots/
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from src import config

LISTING = f"{config.BASE_URL}/concerts?page=1"
EVENT = f"{config.BASE_URL}/theatres/event/esine-meni-algaysyn-aymauytov-pavlodar"
LINK_RE = re.compile(r'href="(/[a-z-]*/?event/[^"]+)"')
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # do not follow
        return None


def plain_http(url: str, ua: str) -> dict:
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    out = {"method": "urllib (no JS)", "user_agent": ua[:30]}
    try:
        with opener.open(req, timeout=20) as resp:
            html = resp.read().decode("utf-8", "replace")
            out.update(status=resp.status, html_bytes=len(html),
                       event_links=len(set(LINK_RE.findall(html))), has_jsonld="ld+json" in html)
    except urllib.error.HTTPError as exc:
        out.update(status=exc.code, location=re.sub(r"enqueuetoken=[^&]+", "enqueuetoken=REDACTED", exc.headers.get("Location") or ""),
                   set_cookie=bool(exc.headers.get("Set-Cookie")), server=exc.headers.get("Server"))
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc)[:200]
    return out


def chromium(url: str, js_enabled: bool, shot: str | None, click_more: bool) -> dict:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = browser.new_context(java_script_enabled=js_enabled, locale="ru-RU")
        page = ctx.new_page()
        challenge_requests: list[str] = []
        page.on("request", lambda r: challenge_requests.append(r.url) if "/cdn-cgi/challenge-platform" in r.url else None)
        resp = page.goto(url, wait_until="domcontentloaded", timeout=config.NAV_TIMEOUT_MS)
        if js_enabled:
            page.wait_for_selector('a[href*="/event/"], script[type="application/ld+json"]',
                                   state="attached", timeout=config.SELECTOR_TIMEOUT_MS)
            page.wait_for_timeout(1500)
        html = page.content()
        out = {"method": f"Chromium (JS {'enabled' if js_enabled else 'disabled'})", "url": url,
               "status": resp.status if resp else None, "title": page.title(),
               "event_links": len(set(page.eval_on_selector_all(
                   'a[href*="/event/"]', "e => e.map(x => x.getAttribute('href'))"))),
               "has_jsonld": "ld+json" in html,
               "challenge_script_requests": len(challenge_requests),
               "cookies": sorted(c["name"] for c in ctx.cookies())}
        if click_more:
            btn = page.locator("button", has_text="Показать ещё").first
            out["show_more_button_present"] = btn.count() > 0
            if btn.count():
                before = btn.inner_text()
                try:
                    btn.click(timeout=3000)
                    page.wait_for_timeout(700)
                except Exception as exc:  # noqa: BLE001
                    out["click_error"] = str(exc).splitlines()[0][:120]
                out["button_label_before"] = before
                out["button_label_after"] = page.locator("button", has_text=re.compile("Показать ещё|Скрыть")).first.inner_text()
        if shot:
            (config.PROJECT_ROOT / "docs" / "screenshots").mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(config.PROJECT_ROOT / "docs/screenshots" / shot))
        browser.close()
    return out


def main() -> None:
    results = [
        plain_http(LISTING, "python-urllib"),
        plain_http(LISTING, BROWSER_UA),
        chromium(LISTING, False, None, False),
        chromium(LISTING, True, "listing_rendered.png", False),
        chromium(EVENT, False, None, True),
        chromium(EVENT, True, "event_rendered.png", True),
    ]
    path = config.REPORTS_DIR / "js_evidence.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"listing": LISTING, "event": EVENT, "results": results},
                               ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
