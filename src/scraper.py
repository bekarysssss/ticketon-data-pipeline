"""Playwright scraper for Ticketon.kz.

Ticketon is a JavaScript single-page application protected by Cloudflare.
We open real pages in headless Chromium, wait for the content explicitly
(no fixed sleeps as the only synchronisation), collect event URLs from the
paginated listings (``/<category>?page=N``) and then read each event page.

Event pages publish a schema.org JSON-LD block (name, dates, venue, city,
price, ...). Pages without it are kept as ``source=dom`` rows with a title
only; the cleaner removes them because required fields are missing.

We never bypass CAPTCHAs / bot protection: if a challenge page is detected
the scraper stops with ``BlockedError``.
"""
from __future__ import annotations

import json
import logging
import re
import time
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import pandas as pd

from src import config

log = logging.getLogger(__name__)

EVENT_PATH_RE = re.compile(r"^/(?:(?P<cat>[a-z0-9-]+)/)?event/(?P<slug>[^/?#]+)/?$")
NON_EVENT_TYPES = {"BreadcrumbList", "Organization", "WebSite", "WebPage", "ItemList", "FAQPage"}


class BlockedError(RuntimeError):
    """Raised when the site shows a bot-protection challenge."""


# --------------------------------------------------------------------------
# Pure parsing helpers (unit-tested without a browser)
# --------------------------------------------------------------------------
def normalize_event_url(href: str, default_category: str) -> tuple[str, str, str] | None:
    """Return ``(event_id, canonical_url, category)`` or ``None`` if not an event link."""
    path = urlparse(href).path
    match = EVENT_PATH_RE.match(path)
    if not match:
        return None
    category = match.group("cat") or default_category
    if category in config.EXCLUDED_CATEGORIES:
        return None
    slug = match.group("slug")
    return slug, f"{config.BASE_URL}{path.rstrip('/')}", category


def _name(value: Any) -> str | None:
    """Extract a readable name from a JSON-LD value (str / dict / list)."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("name")
    if isinstance(value, list):
        names = [n for n in (_name(v) for v in value) if n]
        return ", ".join(names) if names else None
    return str(value)


def _min_price(offers: Any) -> tuple[Any, Any, Any]:
    """Return ``(price, currency, availability)`` using the lowest offer price."""
    items = offers if isinstance(offers, list) else [offers] if offers else []
    best: tuple[float, Any, Any] | None = None
    for off in items:
        if not isinstance(off, dict):
            continue
        raw = off.get("price", off.get("lowPrice"))
        try:
            price = float(raw)
        except (TypeError, ValueError):
            continue
        if best is None or price < best[0]:
            best = (price, off.get("priceCurrency"), off.get("availability"))
    return best if best else (None, None, None)


def parse_event_jsonld(blocks: list[str]) -> dict[str, Any] | None:
    """Find the Event object among raw JSON-LD script contents."""
    for block in blocks:
        try:
            data = json.loads(block)
        except (json.JSONDecodeError, TypeError):
            continue
        for node in data if isinstance(data, list) else [data]:
            if not isinstance(node, dict):
                continue
            node_type = node.get("@type")
            node_type = node_type[0] if isinstance(node_type, list) and node_type else node_type
            if node_type and node_type not in NON_EVENT_TYPES and "startDate" in node:
                return node
    return None


def build_row(event_id: str, url: str, category: str, node: dict[str, Any] | None,
              dom_title: str | None) -> dict[str, Any]:
    """Convert a JSON-LD node (or DOM fallback) to a raw dataset row."""
    scraped_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if node is None:
        return {"event_id": event_id, "event_url": url, "category": category,
                "title": dom_title, "source": "dom", "scraped_at": scraped_at}
    location = node.get("location") or {}
    if isinstance(location, list):
        location = location[0] if location else {}
    address = location.get("address") or {}
    if isinstance(address, str):
        address = {"streetAddress": address}
    price, currency, availability = _min_price(node.get("offers"))
    image = node.get("image")
    if isinstance(image, list):
        image = image[0] if image else None
    return {
        "event_id": event_id,
        "event_url": url,
        "category": category,
        "event_type": node.get("@type"),
        "title": node.get("name") or dom_title,
        "description": node.get("description"),
        "start_datetime": node.get("startDate"),
        "end_datetime": node.get("endDate"),
        "city": address.get("addressLocality"),
        "venue": location.get("name"),
        "street_address": address.get("streetAddress"),
        "price": price,
        "currency": currency,
        "availability": availability,
        "performer": _name(node.get("performer")),
        "organizer": _name(node.get("organizer")),
        "image_url": image if isinstance(image, str) else _name(image),
        "source": "jsonld",
        "scraped_at": scraped_at,
    }


# --------------------------------------------------------------------------
# Browser helpers
# --------------------------------------------------------------------------
def _check_blocked(page) -> None:
    title = (page.title() or "").lower()
    if "just a moment" in title or "attention required" in title or "captcha" in title:
        raise BlockedError(f"Bot-protection challenge detected on {page.url!r}")


def goto_with_retry(page, url: str, wait_selector: str, state: str = "attached") -> None:
    """Open ``url`` and wait for ``wait_selector``; retry with backoff."""
    last_exc: Exception | None = None
    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=config.NAV_TIMEOUT_MS)
            _check_blocked(page)
            page.wait_for_selector(wait_selector, state=state, timeout=config.SELECTOR_TIMEOUT_MS)
            return
        except BlockedError:
            raise
        except Exception as exc:  # noqa: BLE001 - playwright raises several types
            last_exc = exc
            log.warning("Attempt %d/%d failed for %s: %s", attempt, config.MAX_RETRIES, url,
                        str(exc).splitlines()[0])
            time.sleep(2 * attempt)
    raise RuntimeError(f"Failed to load {url}") from last_exc


def collect_event_urls(page, categories=config.CATEGORIES,
                       max_urls: int = config.MAX_EVENT_URLS) -> "OrderedDict[str, tuple[str, str]]":
    """Walk listing pages round-robin over categories; return {event_id: (url, category)}."""
    found: "OrderedDict[str, tuple[str, str]]" = OrderedDict()
    active = list(categories)
    for page_no in range(1, config.MAX_LISTING_PAGES + 1):
        for cat in list(active):
            if len(found) >= max_urls:
                return found
            url = f"{config.BASE_URL}/{cat}?page={page_no}"
            try:
                goto_with_retry(page, url, 'a[href*="/event/"]')
            except BlockedError:
                raise
            except RuntimeError:
                log.error("Listing %s unavailable, skipping category %s", url, cat)
                active.remove(cat)
                continue
            try:
                page.wait_for_load_state("networkidle", timeout=8_000)
            except Exception:  # noqa: BLE001 - networkidle is best-effort
                pass
            hrefs = page.eval_on_selector_all(
                'a[href*="/event/"]', "els => els.map(e => e.getAttribute('href'))")
            new = 0
            for href in hrefs:
                parsed = normalize_event_url(href or "", cat)
                if parsed and parsed[0] not in found and len(found) < max_urls:
                    found[parsed[0]] = (parsed[1], parsed[2])
                    new += 1
            log.info("Listing %s: %d links, %d new (total %d)", url, len(hrefs), new, len(found))
            if new == 0:  # page repeats the last page => category exhausted
                active.remove(cat)
            time.sleep(config.REQUEST_DELAY_SEC)
        if not active:
            break
    return found


def scrape_event(page, event_id: str, url: str, category: str) -> dict[str, Any]:
    """Open one event page and return a raw row."""
    goto_with_retry(page, url, 'script[type="application/ld+json"], h1')
    blocks = page.eval_on_selector_all(
        'script[type="application/ld+json"]', "els => els.map(e => e.textContent)")
    node = parse_event_jsonld(blocks)
    title = None
    if node is None and page.query_selector("h1"):
        title = page.inner_text("h1")
    return build_row(event_id, url, category, node, title)


def run_scraper(output_path=config.RAW_CSV, max_urls: int = config.MAX_EVENT_URLS) -> dict[str, Any]:
    """Run the full scraping stage and write the raw CSV. Returns run statistics."""
    from playwright.sync_api import sync_playwright

    started = time.time()
    rows: list[dict[str, Any]] = []
    failed: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=config.HEADLESS, args=["--no-sandbox", "--disable-dev-shm-usage"])
        try:
            context = browser.new_context(locale="ru-RU", timezone_id="Asia/Almaty")
            page = context.new_page()
            urls = collect_event_urls(page, max_urls=max_urls)
            log.info("Collected %d unique event URLs", len(urls))
            for i, (event_id, (url, category)) in enumerate(urls.items(), 1):
                try:
                    rows.append(scrape_event(page, event_id, url, category))
                except BlockedError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    failed.append(url)
                    log.error("Skipping %s: %s", url, exc)
                if i % 25 == 0:
                    log.info("Scraped %d/%d event pages", i, len(urls))
                time.sleep(config.REQUEST_DELAY_SEC)
        finally:
            browser.close()  # always release the browser

    df = pd.DataFrame(rows).reindex(columns=config.RAW_COLUMNS)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False, encoding="utf-8-sig")
    stats = {
        "urls_collected": len(urls), "rows_scraped": len(df), "pages_failed": len(failed),
        "rows_with_jsonld": int((df["source"] == "jsonld").sum()) if len(df) else 0,
        "seconds": round(time.time() - started, 1), "raw_path": str(output_path),
    }
    log.info("SCRAPE DONE: %s", stats)
    if len(df) == 0:
        raise RuntimeError("Scraper collected 0 rows")
    return stats
