"""Config-driven Playwright scraper for player-prop pages.

Flow per book: load your session cookie (if any) -> open start_url -> click
nav_steps (Baseball -> MLB -> Player Props) -> wait for network idle and
ready_selector -> for each market tab: parse rows with BeautifulSoup, follow
pagination / load-more -> normalize to PropOdds.

If a CAPTCHA, bot challenge, geo-block or error page appears, the book is
logged and skipped. This module deliberately does not solve CAPTCHAs, rotate
proxies or disguise the browser; if a book challenges automated access, use a
source that permits it (see the_odds_api.py) instead.
"""
from __future__ import annotations

import logging
import re
import time
import urllib.robotparser
from typing import Optional
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from . import config
from .parsing import (
    american_to_decimal,
    clean_player_name,
    detect_prop_type,
    detect_side,
    extract_player_name,
    parse_line,
    parse_odds,
)
from .schema import PropOdds, utc_now

log = logging.getLogger("odds.browser")

USER_AGENT_NOTE = "pvdbaseball-odds/0.1"  # used only for the robots.txt check


class BookBlocked(Exception):
    """CAPTCHA / challenge / geo-block detected: skip this book."""


# ---------------------------------------------------------------- helpers


def parse_cookie_string(cookie: str, domain: str) -> list[dict]:
    """'a=1; b=2' -> Playwright cookie dicts for the given domain."""
    out = []
    for part in cookie.split(";"):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        out.append({"name": k.strip(), "value": v.strip(), "domain": domain, "path": "/"})
    return out


def robots_allows(url: str) -> bool:
    if not config.RESPECT_ROBOTS_TXT or not url.startswith("http"):
        return True
    p = urlparse(url)
    rp = urllib.robotparser.RobotFileParser(f"{p.scheme}://{p.netloc}/robots.txt")
    try:
        rp.read()
    except Exception as exc:  # unreachable robots.txt: proceed, but say so
        log.info("robots.txt unreadable for %s (%s); continuing", p.netloc, exc)
        return True
    return rp.can_fetch(USER_AGENT_NOTE, url)


class Throttle:
    def __init__(self, min_delay: float):
        self.min_delay = min_delay
        self._last = 0.0

    def wait(self) -> None:
        gap = time.monotonic() - self._last
        if gap < self.min_delay:
            time.sleep(self.min_delay - gap)
        self._last = time.monotonic()


def check_blocked(page, html: str) -> None:
    for sel in config.BLOCK_MARKERS["selectors"]:
        try:
            if page.locator(sel).count() > 0:
                raise BookBlocked(f"challenge element present: {sel}")
        except BookBlocked:
            raise
        except Exception:
            continue
    text = BeautifulSoup(html, "lxml").get_text(" ", strip=True).lower()[:20000]
    for pat in config.BLOCK_MARKERS["text"]:
        if re.search(pat, text):
            raise BookBlocked(f"block text on page: '{pat}'")


def settle(page, ready_selector: Optional[str], timeout_ms: int) -> None:
    """Wait for network idle, then for the odds element if one is configured."""
    try:
        page.wait_for_load_state("networkidle", timeout=timeout_ms)
    except Exception:
        log.debug("networkidle timed out (long-polling sites never idle); continuing")
    if ready_selector:
        page.wait_for_selector(ready_selector, timeout=timeout_ms)


def click_and_wait(page, selector: str, ready_selector: Optional[str], timeout_ms: int) -> None:
    """Click, then wait until the page actually re-renders.

    SPAs often swap content after a timer or XHR with no navigation, so network
    idle alone can fire before the new rows exist. Poll for a DOM change (up to
    a few seconds), then settle as usual.
    """
    before = page.content()
    page.locator(selector).first.click()
    deadline = time.monotonic() + min(timeout_ms / 1000, 5)
    while time.monotonic() < deadline:
        page.wait_for_timeout(100)
        if page.content() != before:
            break
    settle(page, ready_selector, timeout_ms)


# ---------------------------------------------------------------- extraction


def _text(node, selector: Optional[str]) -> str:
    if node is None or not selector:
        return ""
    el = node.select_one(selector)
    return el.get_text(" ", strip=True) if el else ""


def extract_rows(html: str, book: dict, prop_hint: Optional[str] = None) -> list[PropOdds]:
    """Parse one rendered page into PropOdds (one per row; one-sided rows merged later)."""
    soup = BeautifulSoup(html, "lxml")
    f = book.get("fields", {})
    hint = prop_hint or book.get("prop_type")
    out: list[PropOdds] = []
    ts = utc_now()

    containers = soup.select(book["group_selector"]) if book.get("group_selector") else [soup]
    for group in containers:
        group_player = _text(group, book.get("group_player")) if book.get("group_selector") else ""
        for row in group.select(book["row_selector"]):
            label = _text(row, f.get("label")) if f.get("label") else ""
            raw = row.get_text(" | ", strip=True)
            context = " ".join(x for x in [label, _text(row, f.get("market"))] if x) or raw

            player = clean_player_name(_text(row, f.get("player")) or group_player) or extract_player_name(label or raw)
            prop = detect_prop_type(_text(row, f.get("market")) or context, hint)
            line = parse_line(_text(row, f.get("line"))) if f.get("line") else None
            if line is None:
                line = parse_line(context)

            over = under = None
            if f.get("over") or f.get("under"):
                over = parse_odds(_text(row, f.get("over")))
                under = parse_odds(_text(row, f.get("under")))
            elif f.get("side_odds"):
                side = detect_side(context)
                price = parse_odds(_text(row, f.get("side_odds")))
                if side == "over":
                    over = price
                elif side == "under":
                    under = price
                # 'To record 2+ total bases' style markets have no side: treat as over.
                elif price is not None:
                    over = price

            if not player or not prop or line is None or (over is None and under is None):
                log.debug("[%s] unparsed row: %s", book["name"], raw[:160])
                continue
            out.append(
                PropOdds(
                    player_name=player,
                    prop_type=prop,
                    line=line,
                    over_odds=over,
                    under_odds=under,
                    over_decimal=american_to_decimal(over) if over else None,
                    under_decimal=american_to_decimal(under) if under else None,
                    timestamp=ts,
                    source_book=book["name"],
                    event=_text(row, f.get("event")),
                    raw_text=raw[:500],
                )
            )
    return out


# ---------------------------------------------------------------- per-book run


def _collect_pages(page, book: dict, prop_hint: Optional[str], throttle: Throttle) -> list[PropOdds]:
    rows: list[PropOdds] = []
    max_pages = book.get("max_pages", config.DEFAULT_MAX_PAGES)
    timeout = book.get("timeout_ms", config.NAV_TIMEOUT_MS)

    # "Load more" lists: click until the button disappears, then parse once.
    if book.get("load_more_selector"):
        for _ in range(max_pages):
            btn = page.locator(book["load_more_selector"])
            if btn.count() == 0 or not btn.first.is_visible():
                break
            throttle.wait()
            click_and_wait(page, book["load_more_selector"], None, timeout)

    seen_pages = set()
    for page_no in range(1, max_pages + 1):
        html = page.content()
        check_blocked(page, html)
        sig = hash(html)
        if sig in seen_pages:  # Next button that does nothing: stop
            break
        seen_pages.add(sig)
        got = extract_rows(html, book, prop_hint)
        log.info("[%s] %s page %d: %d rows", book["name"], prop_hint or "props", page_no, len(got))
        rows.extend(got)

        nxt = book.get("next_page_selector")
        if not nxt:
            break
        btn = page.locator(nxt)
        if btn.count() == 0 or not btn.first.is_visible() or not btn.first.is_enabled():
            break
        throttle.wait()
        click_and_wait(page, nxt, book.get("ready_selector"), timeout)
    return rows


def scrape_book(browser, book: dict) -> list[PropOdds]:
    """Scrape one book. Raises on failure; run_books() catches and logs."""
    import os

    if not robots_allows(book["start_url"]):
        raise BookBlocked("robots.txt disallows start_url")

    context = browser.new_context()
    try:
        cookie_env = book.get("cookie_env")
        if cookie_env and os.environ.get(cookie_env):
            domain = book.get("cookie_domain") or urlparse(book["start_url"]).hostname
            context.add_cookies(parse_cookie_string(os.environ[cookie_env], domain))
            log.info("[%s] loaded session cookie from $%s", book["name"], cookie_env)
        elif cookie_env:
            log.info("[%s] $%s not set; scraping logged-out view", book["name"], cookie_env)

        page = context.new_page()
        timeout = book.get("timeout_ms", config.NAV_TIMEOUT_MS)
        page.set_default_timeout(timeout)
        throttle = Throttle(book.get("min_delay_seconds", config.MIN_DELAY_SECONDS))

        throttle.wait()
        resp = page.goto(book["start_url"], wait_until="domcontentloaded")
        if resp is not None and resp.status in (401, 403, 429, 503):
            raise BookBlocked(f"HTTP {resp.status} on start_url")
        settle(page, None, timeout)
        check_blocked(page, page.content())

        for step in book.get("nav_steps", []):
            throttle.wait()
            click_and_wait(page, step, None, timeout)
            check_blocked(page, page.content())
        settle(page, book.get("ready_selector"), timeout)

        tabs = book.get("tabs") or {None: None}
        rows: list[PropOdds] = []
        for prop_type, tab_sel in tabs.items():
            if tab_sel:
                tab = page.locator(tab_sel)
                if tab.count() == 0:
                    log.info("[%s] no tab for %s", book["name"], prop_type)
                    continue
                throttle.wait()
                click_and_wait(page, tab_sel, book.get("ready_selector"), timeout)
            rows.extend(_collect_pages(page, book, prop_type, throttle))
        return rows
    finally:
        context.close()


def run_books(books: list[dict]) -> tuple[list[PropOdds], dict]:
    """Scrape every book; one failing book never stops the batch.

    Returns (rows, status) where status maps book name -> 'ok: N rows' or the error.
    """
    from playwright.sync_api import sync_playwright

    rows: list[PropOdds] = []
    status: dict[str, str] = {}
    if not books:
        return rows, status
    with sync_playwright() as p:
        launch = {"headless": config.HEADLESS}
        if config.CHROMIUM_EXECUTABLE:
            launch["executable_path"] = config.CHROMIUM_EXECUTABLE
        browser = p.chromium.launch(**launch)
        try:
            for book in books:
                name = book["name"]
                try:
                    got = scrape_book(browser, book)
                    rows.extend(got)
                    status[name] = f"ok: {len(got)} rows"
                except BookBlocked as exc:
                    status[name] = f"skipped (blocked): {exc}"
                    log.warning("[%s] skipped, blocked: %s", name, exc)
                except Exception as exc:
                    status[name] = f"error: {type(exc).__name__}: {str(exc).splitlines()[0][:200]}"
                    log.error("[%s] failed: %s", name, status[name])
        finally:
            browser.close()
    return rows, status
