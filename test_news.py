"""
Tests for news.py. They never use the internet: yfinance and requests are replaced
by small fakes with pytest's monkeypatch.

Run:  pytest test_news.py
"""
import json

import news

NEW_FORMAT = {'id': '1', 'content': {
    'title': 'Fed holds rates steady', 'pubDate': '2026-12-01T14:00:00Z',
    'canonicalUrl': {'url': 'https://example.com/fed'}, 'provider': {'displayName': 'Reuters'}}}
OLD_FORMAT = {'title': 'Gold climbs to a record', 'link': 'https://example.com/gold',
              'publisher': 'Bloomberg', 'providerPublishTime': 1764597600}          # 1 Dec 2025, 14:00 UTC

RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>
<item><title>Stocks rise on jobs data - CNBC</title><link>https://example.com/rss1</link>
<pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate><source url="https://cnbc.com">CNBC</source></item>
</channel></rss>"""


class FakeResponse:
    content = RSS

    def raise_for_status(self):
        pass


def broken(*args, **kwargs):
    raise RuntimeError('no internet in tests')


def no_fallback_file(monkeypatch, tmp_path):
    monkeypatch.setattr(news, 'FALLBACK_FILE', tmp_path / 'missing.json')


# ---------------------------------------------------------------- parsing
def test_parses_new_and_old_yfinance_formats():
    new = news.parse_yahoo_item(NEW_FORMAT, 'SPY')
    old = news.parse_yahoo_item(OLD_FORMAT, 'GLD')
    assert new == {'title': 'Fed holds rates steady', 'source': 'Reuters', 'date': '2026-12-01T14:00:00+00:00',
                   'url': 'https://example.com/fed', 'etfs': 'SPY'}
    assert old == {'title': 'Gold climbs to a record', 'source': 'Bloomberg', 'date': '2025-12-01T14:00:00+00:00',
                   'url': 'https://example.com/gold', 'etfs': 'GLD'}


def test_items_with_missing_fields_are_skipped():
    bad_items = [{}, {'content': {}}, {'content': {'title': 'No link'}}, {'title': 'No link either'},
                 {'link': 'https://example.com/no-title'}, None, 'not a dict',
                 {'content': {'title': 'Bad date', 'pubDate': 'yesterday', 'canonicalUrl': {'url': 'https://x.y'}}}]
    parsed = [news.parse_yahoo_item(item, 'SPY') for item in bad_items]
    assert parsed[:7] == [None] * 7
    assert parsed[7]['title'] == 'Bad date' and parsed[7]['date'] is None    # bad date: kept, date unknown


def test_duplicates_are_removed():
    a = {'title': 'Fed holds rates steady', 'source': 'Reuters', 'date': '2026-12-01T14:00:00+00:00',
         'url': 'https://example.com/1', 'etfs': 'SPY'}
    b = dict(a, title='FED HOLDS RATES STEADY ', etfs='AGG')
    c = {'title': 'Something else', 'source': 'X', 'date': '2026-12-02T09:00:00+00:00',
         'url': 'https://example.com/2', 'etfs': 'Market'}
    out = news.clean([a, b, c])
    assert len(out) == 2
    assert out[0]['title'] == 'Fed holds rates steady' and out[0]['etfs'] == 'SPY, AGG'   # relevant one first


# ---------------------------------------------------------------- fallback layers
def test_yfinance_error_falls_back_to_rss(monkeypatch, tmp_path):
    no_fallback_file(monkeypatch, tmp_path)
    monkeypatch.setattr(news.yf, 'Ticker', broken)
    monkeypatch.setattr(news.requests, 'get', lambda *a, **k: FakeResponse())
    result = news.get_headlines()
    assert isinstance(result['headlines'], list)
    assert result['source'] == 'Google News'
    assert result['headlines'][0]['title'] == 'Stocks rise on jobs data'       # " - CNBC" removed
    assert result['headlines'][0]['source'] == 'CNBC'


def test_yfinance_and_rss_fail_uses_saved_file(monkeypatch, tmp_path):
    saved = tmp_path / 'fallback_headlines.json'
    saved.write_text(json.dumps({'as_of': '2026-12-01', 'headlines': [
        {'title': 'Saved headline', 'source': 'WSJ', 'date': '2026-11-30T08:00:00+00:00',
         'url': 'https://example.com/saved', 'etfs': 'Market'}]}), encoding='utf-8')
    monkeypatch.setattr(news, 'FALLBACK_FILE', saved)
    monkeypatch.setattr(news.yf, 'Ticker', broken)
    monkeypatch.setattr(news.requests, 'get', broken)
    result = news.get_headlines()
    assert result['source'] == 'saved' and result['as_of'] == '2026-12-01'
    assert [h['title'] for h in result['headlines']] == ['Saved headline']


def test_everything_fails_returns_empty_list(monkeypatch, tmp_path):
    no_fallback_file(monkeypatch, tmp_path)
    monkeypatch.setattr(news.yf, 'Ticker', broken)
    monkeypatch.setattr(news.requests, 'get', broken)
    assert news.get_headlines() == {'headlines': [], 'source': None}
