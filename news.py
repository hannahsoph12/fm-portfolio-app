"""
Recent headlines for the Crises view of the app.

Live context only: nothing here is used by the backtest or the strategy.
Every network call has a time limit and every error is caught, so the
functions in this file never raise. They try, in this order:
  1. Yahoo Finance news for our five ETFs (yfinance)
  2. Google News RSS (only if Yahoo gives fewer than MIN_LIVE headlines)
  3. the saved file data/fallback_headlines.json
(The one-hour cache and the "last successful fetch" memory live in app.py.)

Each headline is a dict: {'title', 'source', 'date', 'url', 'etfs'}
'date' is an ISO text like '2026-12-03T14:05:00+00:00' (or None), 'etfs' is
e.g. 'SPY, VNQ' or 'Market' for general news.
"""
import concurrent.futures
import datetime as dt
import json
import re
from pathlib import Path

import feedparser
import requests
import yfinance as yf

TICKERS = ['SPY', 'EFA', 'AGG', 'GLD', 'VNQ']
RSS_URL = ('https://news.google.com/rss/search?q=stock+market+OR+inflation+OR+Federal+Reserve'
           '+OR+bond+yields+OR+gold+price&hl=en-US&gl=US&ceid=US:en')
FALLBACK_FILE = Path(__file__).parent / 'data' / 'fallback_headlines.json'
TIMEOUT = 5          # seconds for one web request
YAHOO_WAIT = 8       # seconds we wait for all five Yahoo requests together
MIN_LIVE = 5         # fewer Yahoo headlines than this -> also use Google News
TOP_N = 10

# headlines with these words are shown first (a boost, not a filter)
RELEVANT = re.compile(r'\b(fed|federal reserve|rates?|interest|inflation|yields?|recession|bonds?|treasur\w*|'
                      r'gold|real estate|reits?|oil|tariffs?|cpi|jobs|payrolls)\b', re.IGNORECASE)


# ---------------------------------------------------------------- small helpers
def _iso(when):
    # datetime -> ISO text in UTC (so all dates sort correctly as text)
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    return when.astimezone(dt.timezone.utc).isoformat(timespec='seconds')


def _now():
    return _iso(dt.datetime.now(dt.timezone.utc))


# ---------------------------------------------------------------- layer 1: Yahoo Finance
def parse_yahoo_item(item, ticker):
    """One yfinance news item -> headline dict, or None if title or link is missing.

    yfinance has two formats: newer items keep everything in item['content'],
    older items have 'title', 'link', 'publisher' and 'providerPublishTime'.
    """
    if not isinstance(item, dict):
        return None
    content = item.get('content')
    if isinstance(content, dict):                                   # new format (since 2025)
        title = content.get('title')
        url = (content.get('canonicalUrl') or {}).get('url') or (content.get('clickThroughUrl') or {}).get('url')
        source = (content.get('provider') or {}).get('displayName')
        date = None
        if content.get('pubDate'):
            try:
                date = _iso(dt.datetime.fromisoformat(str(content['pubDate']).replace('Z', '+00:00')))
            except ValueError:
                date = None
    else:                                                           # old format
        title, url, source = item.get('title'), item.get('link'), item.get('publisher')
        date = None
        if item.get('providerPublishTime'):
            try:
                date = _iso(dt.datetime.fromtimestamp(int(item['providerPublishTime']), dt.timezone.utc))
            except (ValueError, TypeError, OverflowError, OSError):
                date = None
    if not title or not url:
        return None
    return {'title': str(title).strip(), 'source': source or 'Yahoo Finance', 'date': date,
            'url': str(url), 'etfs': ticker}


def _yahoo_one(ticker):
    # all news of one ETF; an error gives an empty list
    try:
        items = yf.Ticker(ticker).news or []
    except Exception:
        return []
    out = []
    for item in items:
        h = parse_yahoo_item(item, ticker)
        if h:
            out.append(h)
    return out


def fetch_yahoo(tickers=TICKERS):
    # the five ETFs in parallel; whatever has not arrived after YAHOO_WAIT seconds is skipped
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=len(tickers))
    futures = [pool.submit(_yahoo_one, t) for t in tickers]
    done, _ = concurrent.futures.wait(futures, timeout=YAHOO_WAIT)
    pool.shutdown(wait=False, cancel_futures=True)
    headlines = []
    for f in done:
        try:
            headlines += f.result()
        except Exception:
            pass
    return headlines


# ---------------------------------------------------------------- layer 2: Google News RSS
def fetch_rss(url=RSS_URL):
    try:
        response = requests.get(url, timeout=TIMEOUT)
        response.raise_for_status()
        feed = feedparser.parse(response.content)
    except Exception:
        return []
    headlines = []
    for entry in feed.get('entries', []):
        title, link = entry.get('title'), entry.get('link')
        if not title or not link:
            continue
        source = (entry.get('source') or {}).get('title') or 'Google News'
        if title.endswith(f' - {source}'):               # Google adds " - Publisher" to the title
            title = title[: -len(f' - {source}')]
        date = None
        if entry.get('published_parsed'):
            try:
                date = _iso(dt.datetime(*entry['published_parsed'][:6], tzinfo=dt.timezone.utc))
            except (ValueError, TypeError):
                date = None
        headlines.append({'title': title.strip(), 'source': source, 'date': date, 'url': link, 'etfs': 'Market'})
    return headlines


# ---------------------------------------------------------------- layer 4: saved file
def load_fallback(path=None):
    """Saved headlines: {'headlines': [...], 'source': 'saved', 'as_of': 'YYYY-MM-DD'}, or None."""
    try:
        data = json.loads(Path(path or FALLBACK_FILE).read_text(encoding='utf-8'))
        headlines = [h for h in data.get('headlines', []) if isinstance(h, dict) and h.get('title') and h.get('url')]
    except Exception:
        return None
    if not headlines:
        return None
    return {'headlines': clean(headlines), 'source': 'saved', 'as_of': data.get('as_of')}


# ---------------------------------------------------------------- processing
def clean(headlines, n=TOP_N):
    """Remove duplicates (same title, any case), put relevant headlines first, newest first, keep n."""
    unique = {}
    for h in headlines:
        key = h['title'].strip().lower()
        if key in unique:                                 # same story for two ETFs: keep one, list both ETFs
            old = unique[key]
            tags = [t for t in (old['etfs'] + ', ' + h['etfs']).split(', ') if t]
            old['etfs'] = ', '.join(dict.fromkeys(tags))
        else:
            unique[key] = dict(h)
    items = list(unique.values())
    items.sort(key=lambda h: h.get('date') or '', reverse=True)                 # newest first
    items.sort(key=lambda h: 0 if RELEVANT.search(h['title']) else 1)          # relevant first (stable sort)
    return items[:n]


def fetch_live():
    """Layers 1 and 2. Returns {'headlines': [...], 'source': text, 'fetched_at': ISO text}."""
    yahoo = fetch_yahoo()
    rss = fetch_rss() if len(yahoo) < MIN_LIVE else []
    if yahoo and rss:
        source = 'Yahoo Finance and Google News'
    elif yahoo:
        source = 'Yahoo Finance'
    elif rss:
        source = 'Google News'
    else:
        source = None
    return {'headlines': clean(yahoo + rss), 'source': source, 'fetched_at': _now()}


def get_headlines():
    """Live headlines if possible, otherwise the saved file. Never raises."""
    try:
        live = fetch_live()
        if live['headlines']:
            return live
    except Exception:
        pass
    saved = load_fallback()
    if saved:
        return saved
    return {'headlines': [], 'source': None}
