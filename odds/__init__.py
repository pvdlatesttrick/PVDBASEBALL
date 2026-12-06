"""Hitter prop odds collection (total bases, hits, HR, RBI, strikeouts).

Two sources share one unified schema (see odds/schema.py):
  * the_odds_api.py  - The Odds API (free tier, 500 credits/month), preferred.
  * browser_scraper.py - config-driven Playwright scraper for books you add in config.py.
"""
