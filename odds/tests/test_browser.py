"""End-to-end Playwright test against a local JS-rendered fixture book.

Covers nav steps, network-idle waits, market tabs, pagination, and a CAPTCHA
page being logged and skipped without stopping the batch.
"""
import functools
import http.server
import os
import threading
from pathlib import Path

import pytest

pytest.importorskip("playwright")

from odds import config  # noqa: E402
from odds.browser_scraper import run_books  # noqa: E402
from odds.run import to_frame  # noqa: E402

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def server():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(FIX))
    handler.log_message = lambda *a, **k: None
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(config, "MIN_DELAY_SECONDS", 0.0)
    monkeypatch.setattr(config, "NAV_TIMEOUT_MS", 5000)
    if os.path.exists("/opt/pw-browsers/chromium") and not config.CHROMIUM_EXECUTABLE:
        import glob
        exe = sorted(glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome"))
        if exe:
            monkeypatch.setattr(config, "CHROMIUM_EXECUTABLE", exe[-1])


def test_spa_book_and_captcha_skip(server):
    good = {
        "name": "fixture_book",
        "start_url": f"{server}/book_spa.html",
        "nav_steps": ["text=Baseball", "text=MLB", "text=Player Props"],
        "ready_selector": ".prop-row",
        "tabs": {"total_bases": "text=Total Bases", "hits": "text=Hits"},
        "row_selector": ".prop-row",
        "fields": {"player": ".player-name", "line": ".line", "over": ".odds-over",
                   "under": ".odds-under", "event": ".matchup"},
        "next_page_selector": "a.next",
        "max_pages": 5,
    }
    blocked = {"name": "captcha_book", "start_url": f"{server}/captcha.html", "row_selector": ".x"}
    down = {"name": "down_book", "start_url": "http://127.0.0.1:9/", "row_selector": ".x"}

    rows, status = run_books([blocked, good, down])

    assert status["fixture_book"] == "ok: 6 rows"
    assert status["captcha_book"].startswith("skipped (blocked)")
    assert status["down_book"].startswith("error")

    df = to_frame(rows)
    tb = df[df.prop_type == "total_bases"].set_index("player_name")
    assert len(tb) == 4  # both pages of the paginated market
    assert tb.loc["Aaron Judge", "over_odds"] == -125
    assert tb.loc["Juan Soto", "over_odds"] == 100  # EVEN
    assert tb.loc["Ronald Acuña Jr.", "under_odds"] == -155
    assert tb.loc["Aaron Judge", "event"] == "NYY @ BOS"
    assert len(df[df.prop_type == "hits"]) == 2
