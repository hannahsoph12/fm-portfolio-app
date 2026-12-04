"""
Refresh the saved headlines that the app shows when live news cannot be loaded.

Run from the repository folder before each push:
    python scripts/update_fallback_headlines.py
It fetches live headlines (Yahoo Finance, then Google News) and overwrites
data/fallback_headlines.json. If nothing can be fetched, the file is left as it is.
"""
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # so that "import news" works
import news  # noqa: E402

N_SAVED = 15


def main():
    yahoo = news.fetch_yahoo()
    rss = news.fetch_rss()                      # always both here, to have enough headlines to save
    headlines = news.clean(yahoo + rss, n=N_SAVED)
    if not headlines:
        print('No headlines could be fetched (no internet?). The saved file was not changed.')
        return 1
    data = {'as_of': f'{dt.date.today():%Y-%m-%d}', 'headlines': headlines}
    news.FALLBACK_FILE.parent.mkdir(exist_ok=True)
    news.FALLBACK_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'Saved {len(headlines)} headlines ({len(yahoo)} from Yahoo Finance, {len(rss)} from Google News) '
          f'to {news.FALLBACK_FILE}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
