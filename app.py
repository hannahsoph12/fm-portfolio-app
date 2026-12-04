"""
Streamlit app: Inverse-Volatility Endowment Portfolio.

All calculations come from core.py, which copies the formulas of Data_Backtest.ipynb.
This file only builds the user interface: a home page with buttons and one view per topic.
Run locally with:  streamlit run app.py
"""
import datetime as dt
import html

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core
import export
import news

APP_NAME = 'Inverse-Volatility Endowment Portfolio'
GROUP_NAME = 'Group CM'
NOTEBOOK_URL = 'https://github.com/hannahsoph12/fm-portfolio-app/blob/main/Data_Backtest.ipynb'
SOURCE = 'Source: Yahoo Finance, FRED'

# Display colours, the same as in Data_Backtest.ipynb: each colour means one thing in every chart
PORT_COLORS = {'Inverse vol': '#0072B2',        # blue = our strategy only
               '1/N': '#E69F00',                # orange
               '60/40': '#009E73',              # green
               'Vol-matched 60/40': '#009E73'}  # green, drawn dashed (variant of 60/40)
ETF_COLORS = {'SPY': '#D62728', 'EFA': '#9467BD', 'AGG': '#8C564B',
              'GLD': '#BCBD22', 'VNQ': '#E377C2'}
AUX_COLOR = '#7F7F7F'   # T-bill / risk-free rate
PAIR_COLOR = '#333333'  # SPY-AGG rolling correlation
REF_COLOR = '#B0B0B0'   # reference lines (y = 1, start value)
ETF_NAMES = {'SPY': 'US equities', 'EFA': 'Developed ex-US equities', 'AGG': 'US investment-grade bonds',
             'GLD': 'Gold', 'VNQ': 'US real estate (REITs)'}
FREQ = {'Monthly': 'monthly', 'Quarterly': 'quarterly', 'Annual': 'annually'}
CRISES = {
    'GFC (Oct 2007 - Mar 2009)':    ('2007-10', '2009-03'),
    'COVID crash (Feb - Mar 2020)': ('2020-02', '2020-03'),
    'Rate shock (Jan - Dec 2022)':  ('2022-01', '2022-12'),
}
COSTS_OTHER = 0.005          # operating costs in the required return

# range of the sample slider (the months of these dates are the first / last months of returns)
SAMPLE_MIN, SAMPLE_MAX = dt.date(2005, 1, 1), dt.date(2026, 10, 31)
DEFAULTS = {
    'window': core.VOL_WINDOW, 'tc_bps': 10, 'freq': 'Monthly', 'sample': (SAMPLE_MIN, SAMPLE_MAX),
    'cap': 100, 'fund': 100.0, 'spend': 5.0, 'infl': 2.0,
    **{f'etf_{t}': True for t in core.TICKERS},
}

# the views of the app: id (used in the link, e.g. ?view=crises) -> heading
VIEWS = {'home': 'Home', 'overview': 'Overview', 'endowment': 'Endowment portfolio',
         'builder': 'Portfolio builder', 'crises': 'Crises', 'methodology': 'Methodology'}


# ---------------------------------------------------------------- formatting helpers
def pct(x, d=2):
    return '–' if pd.isna(x) else f'{x:.{d}%}'.replace('-', '−')


def num(x, d=2):
    return '–' if pd.isna(x) else f'{x:.{d}f}'.replace('-', '−')


def pp(x, d=2):
    # difference in percentage points, with sign
    return f'{x * 100:+.{d}f} pp'.replace('-', '−')


def month_label(m):
    return pd.Period(m, 'M').strftime('%b %Y')


def show_html(s):
    # st.markdown would read "$...$" as maths, so dollar signs are escaped
    st.markdown('<div class="x">' + s.replace('$', '&#36;') + '</div>', unsafe_allow_html=True)


def card(key, title, note, info=None):
    # card with a small header (title left, source / date right); info = optional ⓘ tooltip next to the title
    tip = ''
    if info:
        tip = (f'<span class="info" tabindex="0" role="img" aria-label="{html.escape(info, quote=True)}" '
               f'data-tip="{html.escape(info, quote=True)}">ⓘ</span>')
    box = st.container(key=f'card_{key}')
    with box:
        show_html(f'<div class="card-head"><span class="card-title">{html.escape(title)}{tip}</span>'
                  f'<span class="card-note">{html.escape(note)}</span></div>')
    return box


def html_table(df, fmt, index_label='', text_cols=()):
    # simple table: right-aligned numbers, thin row lines, header in small grey capitals
    cls = lambda c: ' class="txt"' if c in text_cols else ''
    head = ''.join(f'<th{cls(c)}>{html.escape(str(c))}</th>' for c in df.columns)
    body = ''
    for idx, row in df.iterrows():
        cells = ''.join(f'<td{cls(col)}>{fmt(idx, col, v)}</td>' for col, v in row.items())
        body += f'<tr><th scope="row">{html.escape(str(idx))}</th>{cells}</tr>'
    return (f'<div class="tbl-wrap"><table class="dt"><thead><tr><th>{html.escape(index_label)}</th>{head}</tr></thead>'
            f'<tbody>{body}</tbody></table></div>')


def note(text):
    show_html(f'<div class="note">{text}</div>')


def style_fig(fig, height=340, yfmt=None, xdates=True):
    # no fixed backgrounds or text colours: Streamlit's theme sets them, so charts work in light and dark mode
    fig.update_layout(
        height=height, margin=dict(l=4, r=8, t=28, b=4),
        font=dict(family='Inter, sans-serif', size=12),
        hovermode='x unified', hoverlabel=dict(font_size=11),
        legend=dict(orientation='h', x=0, y=1.0, xanchor='left', yanchor='bottom', title=None,
                    font=dict(size=11)),
    )
    fig.update_xaxes(showgrid=False, ticks='outside')
    fig.update_yaxes(showgrid=True, gridwidth=1, zeroline=False, ticks='outside')
    if xdates:
        fig.update_xaxes(hoverformat='%b %Y')
    if yfmt:
        fig.update_yaxes(tickformat=yfmt)
    return fig


def plot(fig):
    st.plotly_chart(fig, theme='streamlit', config={'displayModeBar': False, 'responsive': True})


def line_chart(df, yfmt, height=340, hover='.2f'):
    fig = go.Figure()
    for name in df:
        fig.add_trace(go.Scatter(x=df.index, y=df[name], name=name, mode='lines',
                                 line=dict(color=PORT_COLORS.get(name, PORT_COLORS['Inverse vol']), width=1.8),
                                 hovertemplate=f'%{{y:{hover}}}<extra></extra>'))
    return style_fig(fig, height, yfmt)


# ---------------------------------------------------------------- styling
# Colours here work on light and dark backgrounds: text inherits the theme colour, muted text uses
# opacity, and borders / fills are see-through greys. Only the blue top bar has fixed colours.
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
.stApp :is(p, li, label, input, textarea, button, h1, h2, h3, h4, h5, h6, td, th, div, a, summary, small, strong, code) {
  font-family: 'Inter', sans-serif;
}
.kpi-value, .kpi-delta, table.dt td, .settings, .verdict { font-variant-numeric: tabular-nums; }
[data-testid="stMarkdownContainer"]:has(> .x) { margin-bottom: 0 !important; }
div[class*="st-key-card_"] [data-testid="stMarkdownContainer"] :is(p, li) { font-size: 13.5px; line-height: 1.55; }

/* hide Streamlit's header and footer, but keep the sidebar button and the ⋮ menu */
header[data-testid="stHeader"] { visibility: hidden; background: transparent; }
/* the toolbar must stay in the page: it holds the button that reopens the sidebar */
[data-testid="stToolbar"] { visibility: hidden; }
header[data-testid="stHeader"] { z-index: 1000001; }
[data-testid="stExpandSidebarButton"], [data-testid="stMainMenu"] { visibility: visible; color: #FFFFFF; }
[data-testid="stExpandSidebarButton"], [data-testid="stExpandSidebarButton"] *,
[data-testid="stMainMenu"] button, [data-testid="stMainMenu"] button * { color: #FFFFFF !important; }
[data-testid="stAppDeployButton"], footer { display: none !important; }

/* blue top bar */
.topbar { position: fixed; top: 0; left: 0; right: 0; height: 48px; z-index: 1000000;
  background: #0B4EA2; color: #FFFFFF; display: flex; align-items: center;
  justify-content: space-between; padding: 0 64px 0 56px; }
.topbar .brand { font-weight: 600; font-size: 15px; letter-spacing: 0.01em; }
.topbar .asof { font-size: 12px; opacity: 0.9; }
[data-testid="stMainBlockContainer"] { padding-top: 64px; padding-bottom: 32px; max-width: 1440px; }
section[data-testid="stSidebar"] { border-right: 1px solid rgba(128, 128, 128, 0.25); }
/* the sidebar content starts below the blue top bar, so the arrow that closes the sidebar is not hidden
   under the bar; the arrow is always shown (Streamlit shows it only on mouse-over) */
[data-testid="stSidebarContent"] { padding-top: 48px; }
[data-testid="stSidebarHeader"] { height: 44px; }
[data-testid="stSidebarCollapseButton"] { display: inline-flex !important; }
[data-testid="stSidebarCollapseButton"], [data-testid="stSidebarCollapseButton"] * { visibility: visible !important; }
.open-hint { font-size: 12.5px; opacity: 0.75; margin: 2px 0 8px 0; }

/* page heading */
.subtitle { opacity: 0.8; font-size: 14px; margin: -4px 0 2px 0; }
.settings { opacity: 0.7; font-size: 12px; margin-bottom: 4px; }
.sb-title { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em;
  opacity: 0.7; margin: 0 0 4px 0; }
.view-title { font-size: 22px; font-weight: 600; margin: 4px 0 2px 0; }

/* home page: large main buttons */
:is(.st-key-home_overview, .st-key-home_endowment) button { min-height: 76px; }
:is(.st-key-home_overview, .st-key-home_endowment) button p { font-size: 19px; font-weight: 600; }

/* cards */
div[class*="st-key-card_"] { background: rgba(128, 128, 128, 0.04); border: 1px solid rgba(128, 128, 128, 0.25);
  border-radius: 4px; box-shadow: none; padding: 16px; gap: 8px; }
.card-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline;
  column-gap: 16px; row-gap: 2px; margin-bottom: 2px; }
.card-title { font-size: 13px; font-weight: 600; }

/* ⓘ icon with a tooltip (on mouse-over, or on tap on a phone); dark box with white text reads in both themes */
.info { position: relative; display: inline-block; margin-left: 6px; font-weight: 400; opacity: 0.6;
  cursor: help; outline: none; }
.info:hover, .info:focus { opacity: 1; }
.info::after { content: attr(data-tip); position: absolute; left: 0; top: calc(100% + 6px); z-index: 20;
  width: max-content; max-width: 260px; padding: 6px 9px; border-radius: 4px; background: #262730;
  color: #FFFFFF; font-size: 12px; line-height: 1.4; white-space: normal; opacity: 0; visibility: hidden;
  pointer-events: none; transition: opacity 0.12s; }
.info:hover::after, .info:focus::after { opacity: 1; visibility: visible; }
.card-note { font-size: 11px; opacity: 0.7; text-align: right; }
.foot { font-size: 11px; opacity: 0.7; margin-top: 6px; line-height: 1.45; }

/* KPI tiles */
.kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 4px; }
.kpi { border: 1px solid rgba(128, 128, 128, 0.25); border-radius: 4px; padding: 14px 16px; }
.kpi-label { font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; opacity: 0.7; }
.kpi-value { font-size: 26px; font-weight: 600; line-height: 1.25; margin-top: 4px; }
.kpi-delta { font-size: 12px; font-weight: 500; margin-top: 2px; }
.kpi-note { font-size: 11px; opacity: 0.7; margin-top: 6px; }
.up { color: #1F9D55; } .down { color: #D64545; }
@media (max-width: 900px) { .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } }

/* tables (scroll sideways on narrow screens instead of being cut off) */
.tbl-wrap { width: 100%; overflow-x: auto; -webkit-overflow-scrolling: touch; }
table.dt { width: 100%; border-collapse: collapse; font-size: 13px; }
table.dt th, table.dt td { padding: 6px 8px; border: none; border-bottom: 1px solid rgba(128, 128, 128, 0.18);
  white-space: nowrap; }
table.dt td.txt, table.dt thead th.txt { text-align: left; }
table.dt thead th { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em;
  opacity: 0.75; text-align: right; border-bottom: 1px solid rgba(128, 128, 128, 0.35); }
table.dt thead th:first-child, table.dt tbody th { text-align: left; }
table.dt tbody th { font-weight: 500; white-space: normal; min-width: 92px; }
table.dt td.txt { white-space: normal; min-width: 110px; }
table.dt td { text-align: right; }
table.dt tr:last-child th, table.dt tr:last-child td { border-bottom: none; }

/* plain notes instead of coloured boxes */
.note { border-left: 3px solid #0B4EA2; padding: 6px 12px; font-size: 13px; margin: 4px 0; }
.note.warn { border-left-color: #D64545; }
.verdict { font-size: 14px; margin: 2px 0; }

/* headlines */
.news-item { padding: 6px 0; border-bottom: 1px solid rgba(128, 128, 128, 0.18); }
.news-item a { font-size: 14px; font-weight: 500; text-decoration: none; }
.news-item a:hover { text-decoration: underline; }
.news-meta { font-size: 11.5px; opacity: 0.65; margin-top: 2px; }

/* phones */
.mobile-hint { display: none; }
@media (max-width: 640px) {
  .topbar { padding: 0 52px 0 52px; }
  .topbar .brand { font-size: 13px; line-height: 1.2; }
  .topbar .asof { display: none; }
  [data-testid="stMainBlockContainer"] { padding-left: 12px; padding-right: 12px; }
  .kpis { gap: 8px; }
  .kpi { padding: 10px 12px; }
  .kpi-value { font-size: 21px; }
  .kpi-note { display: none; }
  table.dt { font-size: 12px; }
  table.dt th, table.dt td { padding: 5px 5px; }
  div[class*="st-key-card_"] { padding: 12px; }
  .mobile-hint { display: block; font-size: 12px; opacity: 0.8; margin: 2px 0 6px 0; }
}

/* footer of every view: downloads and disclaimer. The download buttons are small and grey (text in the
   theme colour, see-through grey border), a little more visible than the disclaimer, never the primary blue */
.st-key-site_footer { border-top: 1px solid rgba(128, 128, 128, 0.25); margin-top: 24px; padding-top: 10px; gap: 6px; }
.footer-label { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; opacity: 0.7; }
.st-key-footer_downloads button { min-height: 28px !important; padding: 2px 10px !important;
  background: transparent !important; color: inherit !important; opacity: 0.85;
  border: 1px solid rgba(128, 128, 128, 0.45) !important; }
.st-key-footer_downloads button p, .st-key-footer_downloads button span { font-size: 12px !important; }
.st-key-footer_downloads button:hover, .st-key-footer_downloads button:focus-visible,
.st-key-footer_downloads button:active { opacity: 1; color: inherit !important; background: rgba(128, 128, 128, 0.12) !important;
  border-color: rgba(128, 128, 128, 0.8) !important; }
.footer-warn { font-size: 11.5px; opacity: 0.8; }
.disclosure { opacity: 0.7; font-size: 11px; }
</style>
"""



# ---------------------------------------------------------------- data (cached for one day)
@st.cache_data(ttl=86400, show_spinner='Loading prices from Yahoo Finance…')
def get_prices():
    return core.load_prices(core.TICKERS, core.START, core.END)


@st.cache_data(ttl=86400, show_spinner='Loading the T-bill rate from FRED…')
def get_rf():
    try:
        return core.load_rf(core.START, core.END), None
    except Exception:
        return None, 'FRED could not be reached, so the risk-free rate is set to 0 (Sharpe ratio, Sortino ratio and alpha use rf = 0).'


@st.cache_data(ttl=86400, show_spinner='Running the backtest…')
def get_run(window, tc, freq, tickers, cap, first_month, last_month):
    prices = get_prices()
    rf, _ = get_rf()
    return core.run_strategy(prices, rf, window=window, tc=tc, rebal_freq=freq, tickers=list(tickers),
                             max_weight=cap, first_month=first_month, last_month=last_month)


# ---------------------------------------------------------------- headlines (cached for one hour)
@st.cache_data(ttl=3600, show_spinner=False)
def fetch_headlines():
    return news.fetch_live()


@st.cache_resource
def last_good_headlines():
    # one small dict shared by all visitors: remembers the last live result that had headlines
    return {}


def get_headlines():
    # live (cached) -> last successful live result -> saved file; returns None if all are empty
    try:
        live = fetch_headlines()
    except Exception:
        live = {'headlines': []}
    memory = last_good_headlines()
    if live.get('headlines'):
        memory['result'] = live
        return live
    if memory.get('result'):
        return memory['result']
    return news.load_fallback()


# ---------------------------------------------------------------- navigation and settings
def go_to(view):
    st.session_state['view'] = view


def reset_defaults():
    for k, v in DEFAULTS.items():
        st.session_state[k] = v


for k, v in DEFAULTS.items():
    st.session_state.setdefault(k, v)
# Streamlit forgets the value of a widget that is not shown in a run (e.g. the fund size while another
# view is open). Saving every value again at the start of each run keeps them when switching views.
for k in list(DEFAULTS) + ['crisis']:
    if k in st.session_state:
        st.session_state[k] = st.session_state[k]

# the open view: from the link (?view=...) when the page is opened, afterwards from the buttons
if 'view' not in st.session_state:
    requested = st.query_params.get('view', 'home')
    st.session_state['view'] = requested if requested in VIEWS else 'home'
view = st.session_state['view']
if view == 'home':
    if 'view' in st.query_params:
        del st.query_params['view']
else:
    st.query_params['view'] = view          # the link and a browser reload keep this view

# the sidebar is open at the start in every view (also on a phone, where it lies over the page);
# visitors close and open it with Streamlit's arrows (« in the sidebar, » at the top left)
st.set_page_config(layout='wide', page_title=APP_NAME, initial_sidebar_state='expanded')

st.markdown(CSS, unsafe_allow_html=True)    # styles are injected directly (no wrapper)

try:
    prices = get_prices()
except Exception:
    show_html(f'<div class="topbar"><span class="brand">{APP_NAME}</span></div>')
    note('Price data could not be loaded from Yahoo Finance. Please reload the page in a few minutes.')
    st.stop()
rf_all, rf_msg = get_rf()
last_date = prices.index[-1]
AS_OF = f'As of {last_date:%d %b %Y}'

show_html(f'<div class="topbar"><span class="brand">{APP_NAME}</span>'
          f'<span class="asof">Data as of {last_date:%d %B %Y}</span></div>')

# ---------------------------------------------------------------- sidebar (same widgets in every view)
with st.sidebar:
    show_html('<div class="sb-title">Assumptions</div>')
    st.slider('Volatility window (trading days)', 21, 504, key='window',
              help='Number of past daily returns used to estimate each ETF\'s volatility.')
    st.slider('Transaction cost (bps per $ traded)', 0, 50, key='tc_bps')
    st.selectbox('Rebalancing', list(FREQ), key='freq',
                 help='Between rebalancing dates the weights drift with prices (no trades, no costs).')
    st.slider('Sample (first and last month of returns)', min_value=SAMPLE_MIN, max_value=SAMPLE_MAX,
              key='sample', format='MMM YYYY',
              help='The sample starts at the earliest when the first weights can be computed.')
    if view == 'builder':
        show_html('<div class="sb-title">Portfolio builder</div>')
        for t in core.TICKERS:
            st.checkbox(f'{t} · {ETF_NAMES[t]}', key=f'etf_{t}')
        st.slider('Max weight per asset (%)', 20, 100, key='cap', help='100% = no cap. '
                  'The excess weight goes to the other ETFs in proportion to their weights.')
    else:
        st.caption('Choose the ETFs and a weight cap in the **Portfolio builder** view.')
    st.button('Reset to defaults', on_click=reset_defaults, width='stretch')
    show_html('<div class="settings">Defaults reproduce the prospectus results.</div>')

selected = tuple(t for t in core.TICKERS if st.session_state[f'etf_{t}'])
window = st.session_state['window']
tc = st.session_state['tc_bps'] / 10000
freq_label = st.session_state['freq']
cap = st.session_state['cap'] / 100
first_month, last_month = (f'{d:%Y-%m}' for d in st.session_state['sample'])

# ---------------------------------------------------------------- heading and navigation
if view != 'home':
    show_html('<div class="mobile-hint">» Tap the arrows at the top left to change the assumptions.</div>')
    nav = st.container(horizontal=True, gap='small')
    nav.button('← Home', on_click=go_to, args=('home',), key='nav_home', type='tertiary')
    for v in ['overview', 'endowment', 'builder', 'crises', 'methodology']:
        nav.button(VIEWS[v], on_click=go_to, args=(v,), key=f'nav_{v}', disabled=(v == view))
    show_html(f'<div class="view-title">{html.escape(VIEWS[view])}</div>')

if len(selected) < 2:
    note('Select at least two ETFs in the portfolio builder.')
    if view != 'builder':
        st.button('Open the Portfolio builder', on_click=go_to, args=('builder',))
    st.stop()

try:
    run = get_run(window, tc, FREQ[freq_label], selected, None if cap >= 1 else cap, first_month, last_month)
except ValueError as e:
    note(html.escape(str(e)) + ' Choose a longer sample in the sidebar.')
    st.stop()

rets, rf = run['rets'], run['rf']
perf = core.performance_table(rets, rf)
start_m, end_m = rets.index[0], rets.index[-1]
SAMPLE = f'{start_m:%b %Y} – {end_m:%b %Y}'
eff_cap = max(cap, 1 / len(selected))
SETTINGS = (f'Sample {SAMPLE} ({len(rets)} months) · {window}-day volatility · '
            f'{st.session_state["tc_bps"]} bps costs · {freq_label.lower()} rebalancing · '
            f'{len(selected)} ETFs ({", ".join(selected)}) · '
            f'{"no cap" if cap >= 1 else f"max weight {eff_cap:.0%}"}')


def show_settings_and_notes():
    show_html(f'<div class="settings">{SETTINGS}</div>')
    if rf_msg:
        note(rf_msg)
    if cap < 1 / len(selected):
        note(f'A cap of {cap:.0%} is not possible with {len(selected)} ETFs; the cap is set to {eff_cap:.1%} (equal weights).')


def assumptions(extra=None):
    # the current sidebar settings, for the exported files
    a = {
        'Data as of': f'{last_date:%d %b %Y}',
        'Sample': f'{SAMPLE} ({len(rets)} months)',
        'Volatility window (trading days)': window,
        'Transaction cost (bps per $ traded)': st.session_state['tc_bps'],
        'Rebalancing': freq_label,
        'ETFs': ', '.join(selected),
        'Max weight per asset': 'no cap' if cap >= 1 else f'{eff_cap:.0%}',
        'Risk-free rate': 'set to 0 (FRED not reachable)' if rf_msg else '3-month T-bill (FRED DTB3)',
    }
    a.update(extra or {})
    return a


def summary_sentences():
    # plain-English summary of the Overview (also used in the PDF report)
    iv, bm = perf['Inverse vol'], perf['60/40']
    better = 'better' if iv['Sharpe ratio'] > bm['Sharpe ratio'] else 'worse'
    signif = ('statistically significant' if abs(iv['Alpha t-stat']) >= 2
              else 'not statistically significant')
    return [f"From {SAMPLE}, the inverse-volatility portfolio grew by {pct(iv['CAGR'])} a year with "
            f"{pct(iv['Ann. volatility'])} volatility, against {pct(bm['CAGR'])} and {pct(bm['Ann. volatility'])} "
            f"for 60/40.",
            f"Its largest fall from a peak was {pct(iv['Max drawdown'], 1)}, compared with "
            f"{pct(bm['Max drawdown'], 1)} for 60/40.",
            f"Per unit of risk it did {better} than 60/40 "
            f"(Sharpe {num(iv['Sharpe ratio'])} vs {num(bm['Sharpe ratio'])}), and its alpha of "
            f"{pct(iv['Alpha vs 60/40 (ann.)'])} a year is {signif} (t = {num(iv['Alpha t-stat'])})."]


def vol_matched_sentence():
    # the vol-matched 60/40 check of the Crises view, in one sentence
    k, vm = core.vol_matched(rets['Inverse vol'], rets['60/40'], rf)
    return (f'Scaled down to the volatility of the inverse-volatility portfolio (k = {k:.2f}, rest in T-bills), '
            f'60/40 had a max drawdown of {pct(core.drawdown(vm).min())} vs {pct(perf.loc["Max drawdown", "Inverse vol"])} '
            f'for the strategy, so lower risk explains only part of the smaller losses '
            f'(a diagnostic check with full-sample volatility, not a tradable strategy).')


PCT_ROWS = {'Ann. mean return', 'CAGR', 'Ann. volatility', 'Alpha vs 60/40 (ann.)', 'Max drawdown'}


def fmt_perf(row, col, v):
    if row == 'Final value of $1':
        return '–' if pd.isna(v) else f'${v:.2f}'
    return pct(v) if row in PCT_ROWS else num(v)


XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

# downloads of the open view: the view adds them here, and show_footer() puts them at the bottom of the page
FOOTER = {'files': [], 'warnings': []}


def add_download(label, data, file_name, mime):
    FOOTER['files'].append({'label': label, 'data': data, 'file_name': file_name, 'mime': mime})


def show_footer():
    with st.container(key='site_footer'):
        if FOOTER['files']:
            show_html('<div class="footer-label">Downloads (current assumptions)</div>')
            row = st.container(horizontal=True, gap='small', key='footer_downloads')
            for i, f in enumerate(FOOTER['files']):
                row.download_button(f['label'], f['data'], file_name=f['file_name'], mime=f['mime'],
                                    icon=':material/download:', on_click='ignore', key=f'download_{i}')
        for w in FOOTER['warnings']:
            show_html(f'<div class="footer-warn">{html.escape(w)}</div>')
        show_html(f'<div class="disclosure">Backtested, hypothetical results. Past performance is not indicative of '
                  f'future results. For educational purposes only – not investment advice. {GROUP_NAME}, Nova SBE, 2026.</div>')


# ================================================================ HOME
def show_home():
    iv, bm = perf['Inverse vol'], perf['60/40']
    show_html(f'<div class="view-title">{APP_NAME}</div>')
    show_html('<div class="subtitle">Backtest of an inverse-volatility portfolio of five ETFs (SPY, EFA, AGG, GLD, VNQ) '
              'for US university endowments with &#36;50m–&#36;1bn in assets, compared with 1/N and 60/40 '
              'benchmarks.</div>')
    show_settings_and_notes()
    show_html('<div class="open-hint">» The assumptions are in the sidebar on the left. Close and open it '
              'with the arrows (« in the sidebar, » at the top left).</div>')

    # three key figures of the strategy, from the same performance table as the Overview
    m1, m2, m3 = st.columns(3)
    m1.metric('CAGR · Inverse vol', pct(iv['CAGR']), f"{(iv['CAGR'] - bm['CAGR']) * 100:+.2f} pp vs 60/40",
              border=True)
    m2.metric('Ann. volatility · Inverse vol', pct(iv['Ann. volatility']),
              f"{(iv['Ann. volatility'] - bm['Ann. volatility']) * 100:+.2f} pp vs 60/40",
              delta_color='inverse', border=True)
    m3.metric('Max drawdown · Inverse vol', pct(iv['Max drawdown']),
              f"{(iv['Max drawdown'] - bm['Max drawdown']) * 100:+.2f} pp vs 60/40", border=True)

    b1, b2 = st.columns(2)
    b1.button('Overview', key='home_overview', type='primary', width='stretch', on_click=go_to, args=('overview',),
              help='Key figures, growth of $1 and all performance measures, with downloads (CSV, Excel, PDF).')
    b2.button('Endowment portfolio', key='home_endowment', type='primary', width='stretch',
              on_click=go_to, args=('endowment',),
              help='Yearly payouts for your fund size, spending and inflation, and whether the required return was met.')

    s1, s2, s3 = st.columns(3)
    s1.button('Crises', key='home_crises', width='stretch', on_click=go_to, args=('crises',))
    s2.button('Methodology', key='home_methodology', width='stretch', on_click=go_to, args=('methodology',))
    s3.button('Portfolio builder', key='home_builder', width='stretch', on_click=go_to, args=('builder',))


# ================================================================ OVERVIEW
def show_overview():
    show_settings_and_notes()
    iv, bm = perf['Inverse vol'], perf['60/40']

    def kpi(label, value, diff, better_if_higher, diff_text):
        good = diff > 0 if better_if_higher else diff < 0
        cls = 'up' if good else 'down'
        if abs(diff) < 1e-12:
            cls = ''
        return (f'<div class="kpi"><div class="kpi-label">{label}</div><div class="kpi-value">{value}</div>'
                f'<div class="kpi-delta {cls}">{diff_text} vs 60/40</div>'
                f'<div class="kpi-note">Inverse vol · {SAMPLE}</div></div>')

    show_html('<div class="kpis">'
              + kpi('CAGR', pct(iv['CAGR']), iv['CAGR'] - bm['CAGR'], True, pp(iv['CAGR'] - bm['CAGR']))
              + kpi('Ann. volatility', pct(iv['Ann. volatility']), iv['Ann. volatility'] - bm['Ann. volatility'],
                    False, pp(iv['Ann. volatility'] - bm['Ann. volatility']))
              + kpi('Sharpe ratio', num(iv['Sharpe ratio']), iv['Sharpe ratio'] - bm['Sharpe ratio'], True,
                    f"{iv['Sharpe ratio'] - bm['Sharpe ratio']:+.2f}".replace('-', '−'))
              + kpi('Max drawdown', pct(iv['Max drawdown']), iv['Max drawdown'] - bm['Max drawdown'], True,
                    pp(iv['Max drawdown'] - bm['Max drawdown']))
              + '</div>')

    # short plain-English summary
    note(' '.join(summary_sentences()))

    c1, c2 = st.columns([5, 4], gap='small')
    with c1:
        with card('growth', 'Growth of $1, net of transaction costs', SOURCE):
            growth = pd.DataFrame({n: core.wealth(rets[n]) for n in core.PORTFOLIOS})
            fig = line_chart(growth, yfmt='$.2f', height=360, hover='$.2f')
            fig.add_hline(y=1, line=dict(color=REF_COLOR, width=1, dash='dot'))
            plot(fig)
    with c2:
        with card('perf', 'Performance measures', 'Monthly data, net of costs'):
            show_html(html_table(perf, fmt_perf))
            show_html('<div class="foot">Alpha, beta and information ratio vs 60/40 '
                      '(regression on excess returns). – = not defined for 60/40 against itself.</div>')

    # downloads (shown in the footer of the page)
    table = perf.rename_axis('Measure')
    settings = pd.Series(assumptions(), name='Value').rename_axis('Assumption').to_frame()
    add_download('Performance table (CSV)', table.to_csv().encode('utf-8'), 'inverse_vol_performance.csv', 'text/csv')
    add_download('Performance table (Excel)', export.excel_bytes({'Performance': table, 'Assumptions': settings}),
                 'inverse_vol_performance.xlsx', XLSX)
    try:
        shown = pd.DataFrame({c: [fmt_perf(r, c, perf.loc[r, c]) for r in perf.index] for c in perf.columns},
                             index=perf.index)
        pdf = export.pdf_report(
            title=APP_NAME, generated=f'{dt.datetime.now():%d %b %Y, %H:%M}', assumptions=assumptions(),
            table=shown, sentences=summary_sentences() + [vol_matched_sentence()],
            footer=f'Backtested, hypothetical results. Past performance is not indicative of future results. '
                   f'For educational purposes only - not investment advice. {GROUP_NAME}, Nova SBE, 2026.')
        add_download('Summary report (PDF)', pdf, 'inverse_vol_summary.pdf', 'application/pdf')
    except Exception:
        FOOTER['warnings'].append('The PDF report could not be created right now.')


# ================================================================ ENDOWMENT
def show_endowment():
    show_settings_and_notes()
    i1, i2, i3 = st.columns(3)
    i1.number_input('Fund size ($m)', min_value=1.0, max_value=10000.0, step=10.0, key='fund', format='%.0f')
    i2.slider('Spending rate (% of value, paid each June)', 3.0, 7.0, step=0.1, key='spend')
    i3.number_input('Inflation (% per year)', min_value=0.0, max_value=10.0, step=0.1, key='infl', format='%.1f')
    fund, spend, infl = st.session_state['fund'], st.session_state['spend'] / 100, st.session_state['infl'] / 100

    sims = {n: core.payout_simulation(rets[n], fund, spend, infl) for n in core.PORTFOLIOS}
    payouts = pd.DataFrame({n: sims[n][1] for n in core.PORTFOLIOS})
    real_vals = pd.DataFrame({n: sims[n][2] for n in core.PORTFOLIOS})

    if payouts.empty:
        note('The selected sample contains no June, so there is no payout to show.')
        return

    c1, c2 = st.columns(2, gap='small')
    with c1:
        with card('payout', 'Yearly payout ($m)', f'Paid at the end of June · {SOURCE}'):
            fig = go.Figure()
            for n in core.PORTFOLIOS:
                fig.add_trace(go.Bar(x=payouts.index, y=payouts[n], name=n, marker_color=PORT_COLORS[n],
                                     hovertemplate='$%{y:.2f}m<extra></extra>'))
            style_fig(fig, 320, xdates=False)
            fig.update_layout(barmode='group', bargap=0.25, bargroupgap=0.05)
            fig.update_xaxes(tickformat='d', title=None, hoverformat='d')
            fig.update_yaxes(tickprefix='$', ticksuffix='m')
            plot(fig)
    with c2:
        with card('real', 'Real endowment value after payouts ($m)',
                  f'Start-year dollars, deflated at {infl:.1%} a year'):
            fig = line_chart(real_vals, yfmt=None, height=320, hover='$.1f')
            fig.update_yaxes(tickprefix='$', ticksuffix='m')
            fig.add_hline(y=fund, line=dict(color=REF_COLOR, width=1, dash='dot'))
            plot(fig)

    rows, numbers = {}, {}
    for n in core.PORTFOLIOS:
        values, p, real = sims[n]
        cuts = core.payout_cuts(p)
        rows[n] = {
            'Total payouts ($m)':        f'${p.sum():,.1f}',
            'Largest payout cut':        pct(cuts['largest_cut'], 1),
            'Year of largest cut':       f"FY{cuts['year']}" if cuts['year'] else '–',
            'Years with a payout cut':   f"{cuts['n_cuts']} of {cuts['n_changes']}",
            'Final nominal value ($m)':  f'${values.iloc[-1]:,.1f}',
            'Final real value ($m)':     f'${real.iloc[-1]:,.1f}',
            'Real value vs start':       pct(real.iloc[-1] / fund - 1, 1),
        }
        # the same values as numbers, for the downloads
        numbers[n] = {
            'Total payouts ($m)':        p.sum(),
            'Largest payout cut':        cuts['largest_cut'],
            'Year of largest cut':       cuts['year'],
            'Years with a payout cut':   cuts['n_cuts'],
            'Payout changes':            cuts['n_changes'],
            'Final nominal value ($m)':  values.iloc[-1],
            'Final real value ($m)':     real.iloc[-1],
            'Real value vs start':       real.iloc[-1] / fund - 1,
        }
    with card('payout_table', 'Payout stability', f'{len(payouts)} payouts, FY{payouts.index[0]}–FY{payouts.index[-1]} · {AS_OF}'):
        show_html(html_table(pd.DataFrame(rows), lambda r, c, v: v))

    required = (1 + spend) * (1 + infl) * (1 + COSTS_OTHER) - 1
    with card('verdict', 'Required return', 'Client objective: preserve real value after spending'):
        show_html(f'<div class="verdict">Required return = (1 + {spend:.1%} spending) × (1 + {infl:.1%} inflation) '
                  f'× (1 + {COSTS_OTHER:.1%} costs) − 1 = <b>{pct(required)}</b></div>')
        for n in core.PORTFOLIOS:
            c = perf.loc['CAGR', n]
            gap = c - required
            word = 'met' if gap >= 0 else 'did not meet'
            cls = 'up' if gap >= 0 else 'down'
            show_html(f'<div class="verdict">{n}: CAGR {pct(c)} – <span class="{cls}">{word}</span> '
                      f'the required return ({pp(gap)}).</div>')

    # downloads (shown in the footer of the page)
    stability = pd.DataFrame(numbers).rename_axis('Measure')
    yearly = payouts.rename_axis('Fiscal year (ends June)')
    settings = pd.Series(assumptions({'Fund size ($m)': fund, 'Spending rate': f'{spend:.1%}',
                                      'Inflation (per year)': f'{infl:.1%}',
                                      'Required return': f'{required:.2%}'}),
                         name='Value').rename_axis('Assumption').to_frame()
    add_download('Payout stability (CSV)', stability.to_csv().encode('utf-8'), 'inverse_vol_payouts.csv', 'text/csv')
    add_download('Payouts (Excel)', export.excel_bytes({'Payout stability': stability, 'Yearly payouts': yearly,
                                                        'Assumptions': settings}),
                 'inverse_vol_payouts.xlsx', XLSX)


# ================================================================ PORTFOLIO BUILDER
def show_builder():
    show_settings_and_notes()
    st.caption('Choose the ETFs and a maximum weight per asset in the sidebar. All views use this portfolio.')
    d = core.daily_returns(prices)
    w_all = core.inv_vol_weights(d, window, None if cap >= 1 else cap, list(selected))
    w_now = w_all.iloc[-1]
    vol_now = core.month_end_vol(d, window, list(selected)).iloc[-1]
    rc_now = core.risk_contributions(w_now, d[list(selected)].iloc[-window:].cov())
    based_on = f'Based on {window} daily returns up to {last_date:%d %b %Y}'

    c1, c2 = st.columns([2, 3], gap='small')
    with c1:
        with card('w_now', 'Current weights', based_on):
            order = w_now.sort_values().index
            fig = go.Figure(go.Bar(x=w_now[order], y=list(order), orientation='h',
                                   marker_color=[ETF_COLORS[t] for t in order],
                                   text=[pct(v, 1) for v in w_now[order]], textposition='outside',
                                   hovertemplate='%{y}: %{x:.1%}<extra></extra>'))
            style_fig(fig, 260, xdates=False)
            fig.update_layout(hovermode='closest', showlegend=False)
            fig.update_xaxes(tickformat='.0%', range=[0, max(w_now.max() * 1.25, 0.3)], showgrid=True)
            fig.update_yaxes(showgrid=False)
            plot(fig)
    with c2:
        with card('w_table', 'Volatility, weight and share of risk', based_on):
            tbl = pd.DataFrame({'Asset class': [ETF_NAMES[t] for t in selected],
                                'Ann. volatility': vol_now[list(selected)].values,
                                'Weight': w_now[list(selected)].values,
                                'Share of risk': rc_now[list(selected)].values}, index=list(selected))
            show_html(html_table(tbl, lambda r, c, v: v if c == 'Asset class' else pct(v, 1),
                                 text_cols=('Asset class',)))
            show_html('<div class="foot">Share of risk = w<sub>i</sub>(Σw)<sub>i</sub> / '
                      'w′Σw, using the covariance of the same daily returns.</div>')

    with card('w_hist', 'Weights over time (inverse vol)',
              f'{SAMPLE} · after each month-end trade; drifted between rebalancing dates'):
        held = run['held_weights']['Inverse vol'][list(selected)]
        fig = go.Figure()
        for t in selected:
            fig.add_trace(go.Scatter(x=held.index, y=held[t], name=t, mode='lines', stackgroup='w',
                                     line=dict(width=0.5, color=ETF_COLORS[t]), fillcolor=ETF_COLORS[t] + 'D9',
                                     hovertemplate='%{y:.1%}<extra></extra>'))
        style_fig(fig, 320, yfmt='.0%')
        fig.update_yaxes(range=[0, 1])
        plot(fig)
    add_download('Weights over time (CSV)', held.to_csv(float_format='%.6f').encode('utf-8'),
                 'inverse_vol_weights.csv', 'text/csv')


# ================================================================ CRISES
def show_crises():
    show_settings_and_notes()
    crisis = st.selectbox('Crisis period', list(CRISES), key='crisis')
    c_start, c_end = CRISES[crisis]
    in_sample = (pd.Period(c_start, 'M') >= start_m.to_period('M')) and (pd.Period(c_end, 'M') <= end_m.to_period('M'))
    if not in_sample:
        note('This crisis is not fully inside the selected sample. Extend the sample in the sidebar.')
    else:
        win = rets.loc[c_start:c_end]
        dd = pd.DataFrame({n: core.drawdown(win[n]) for n in core.PORTFOLIOS})
        c1, c2 = st.columns([3, 2], gap='small')
        with c1:
            with card('crisis_dd', 'Drawdown during the crisis',
                      f'{month_label(c_start)} – {month_label(c_end)} · month-end values'):
                fig = line_chart(dd, yfmt='.0%', height=320, hover='.1%')
                plot(fig)
        with c2:
            with card('crisis_tbl', 'Crisis performance', f'Net of costs · {SOURCE}'):
                ct = pd.DataFrame({'Total return': (1 + win).prod() - 1,
                                   'Max drawdown': dd.min()})
                show_html(html_table(ct, lambda r, c, v: pct(v)))
                show_html('<div class="foot">Monthly data: losses within a month '
                          '(e.g. the low of 23 March 2020) are not fully captured.</div>')

    with card('full_dd', 'Drawdown from previous peak, full sample', f'{SAMPLE} · {SOURCE}'):
        dd_full = pd.DataFrame({n: core.drawdown(rets[n]) for n in core.PORTFOLIOS})
        k, vm = core.vol_matched(rets['Inverse vol'], rets['60/40'], rf)
        dd_vm = core.drawdown(vm)
        fig = line_chart(dd_full, yfmt='.0%', height=320, hover='.1%')
        fig.add_trace(go.Scatter(x=dd_vm.index, y=dd_vm, name='Vol-matched 60/40', mode='lines',
                                 line=dict(color=PORT_COLORS['Vol-matched 60/40'], width=1.4, dash='dash'),
                                 hovertemplate='%{y:.1%}<extra></extra>'))
        plot(fig)
        show_html(f'<div class="foot">The dashed line is 60/40 scaled to the volatility of the inverse-volatility '
                  f'portfolio (k = {k:.2f}, rest in T-bills): its max drawdown is {pct(dd_vm.min())} vs '
                  f'{pct(dd_full["Inverse vol"].min())} for the strategy – a diagnostic check that uses '
                  f'full-sample volatility, not a tradable strategy.</div>')

    show_headlines()      # last, so the backtest content above never waits for the news


def show_headlines():
    with card('news', 'Recent headlines that could affect our portfolio', 'Yahoo Finance · Google News',
              info='Live headlines for context only. They are not part of the backtest or the strategy.'):
        try:
            with st.spinner('Loading headlines…'):
                result = get_headlines()
            if not result or not result.get('headlines'):
                st.info('No headlines available right now.')
                return
            for h in result['headlines']:
                url = str(h.get('url', ''))
                if not url.startswith(('https://', 'http://')):
                    continue
                date = '' if not h.get('date') else f"{pd.Timestamp(h['date']):%d %b %Y}"
                meta = ' · '.join(x for x in [h.get('source'), date, h.get('etfs')] if x)
                show_html(f'<div class="news-item"><a href="{html.escape(url, quote=True)}" target="_blank" '
                          f'rel="noopener noreferrer">{html.escape(str(h["title"]))}</a>'
                          f'<div class="news-meta">{html.escape(meta)}</div></div>')
            if result.get('source') == 'saved':
                st.caption(f"Saved headlines as of {result.get('as_of') or 'an earlier date'} "
                           f"(live news could not be loaded).")
            else:
                fetched = pd.Timestamp(result['fetched_at'])
                st.caption(f"Live from {result['source']} · fetched {fetched:%d %b %Y, %H:%M} UTC "
                           f"(updated at most once an hour).")
            st.button('Refresh headlines', on_click=fetch_headlines.clear, key='news_refresh')
        except Exception:
            st.info('No headlines available right now.')


# ================================================================ METHODOLOGY
def show_methodology():
    show_settings_and_notes()
    c1, c2 = st.columns(2, gap='small')
    with c1:
        with card('m_data', 'Data', SOURCE):
            st.markdown(
                '- **Prices:** daily adjusted closes from Yahoo Finance (`yfinance`, `auto_adjust=True`, so '
                'returns include dividends), 1 Dec 2004 – 30 Oct 2026.\n'
                '- **ETFs:** SPY (US equities), EFA (developed ex-US equities), AGG (US bonds), GLD (gold), '
                'VNQ (US REITs).\n'
                '- **Risk-free rate:** 3-month T-bill (FRED series DTB3), converted to a monthly rate '
                '(1 + r/100)^(1/12) − 1 and lagged one month.\n'
                '- **Frequency:** daily returns for volatility, monthly returns for the portfolios.')
    with c2:
        with card('m_assump', 'Assumptions', 'Defaults reproduce the prospectus results'):
            st.markdown(
                '- Volatility window 252 trading days; monthly rebalancing; costs of 10 bps per dollar traded, '
                'including the first purchase from cash, deducted from the next month\'s return.\n'
                '- 1/N holds the selected ETFs in equal weights; 60/40 is always 60% SPY and 40% AGG. All three '
                'use the same dates and costs.\n'
                '- Quarterly rebalancing trades at the end of March, June, September and December; annual '
                'rebalancing at the end of December. In between, weights drift and nothing is traded.\n'
                '- The weight cap moves the excess weight to the other ETFs in proportion to their weights.\n'
                '- Sortino ratio: the target return is the risk-free rate, so only months in which a portfolio '
                'earns less than the T-bill count as downside.\n'
                '- Calmar ratio: CAGR divided by the size of the maximum drawdown (as a positive number), both '
                'over the full sample. It shows how much yearly growth a portfolio delivered per unit of its worst '
                'loss.\n'
                '- Payouts: spending rate × current value at the end of each June (US fiscal year end), no '
                'smoothing rule; real values are deflated by the chosen inflation rate.\n'
                '- Required return = (1 + spending) × (1 + inflation) × (1 + 0.5% costs) − 1, about 7.6% with the '
                'defaults.')

    with card('m_formulas', 'Strategy and formulas', 'Same as Data_Backtest.ipynb'):
        f1, f2 = st.columns(2, gap='medium')
        with f1:
            st.markdown('Inverse-volatility weights at each month-end, held during the next month '
                        '(σ from the last N daily returns):')
            st.latex(r'w_i = \frac{1/\sigma_i}{\sum_{j} 1/\sigma_j}, \qquad \sigma_i = \text{sd}(r^{daily}_i)\,\sqrt{252}')
            st.markdown('Net return after trading costs c (turnover = sum of absolute weight changes, '
                        'charged in the next month):')
            st.latex(r'r^{net}_{t+1} = \sum_i w_{i,t}\, r_{i,t+1} \;-\; c \sum_i \left| w^{target}_{i,t} - w^{drift}_{i,t} \right|')
        with f2:
            st.markdown('Performance measures from T monthly returns:')
            st.latex(r'\text{CAGR} = \Big(\prod_t (1+r_t)\Big)^{12/T} - 1, \qquad \sigma = \text{sd}(r_t)\sqrt{12}')
            st.latex(r'\text{Sharpe} = \frac{12\;\overline{r_t - r_{f,t}}}{\sqrt{12}\;\text{sd}(r_t - r_{f,t})}, \qquad '
                     r'\text{IR} = \frac{12\;\overline{r_t - r_{B,t}}}{\sqrt{12}\;\text{sd}(r_t - r_{B,t})}')
            st.latex(r'\text{Sortino} = \frac{12\;\overline{r_t - r_{f,t}}}'
                     r'{\sqrt{12}\;\sqrt{\tfrac{1}{T}\sum_t \min(r_t - r_{f,t},\,0)^2}}')
            st.latex(r'\text{Calmar} = \frac{\text{CAGR}}{\left|\text{Max drawdown}\right|}')
            st.latex(r'r_t - r_{f,t} = \alpha + \beta\,(r_{B,t} - r_{f,t}) + \varepsilon_t \quad (B = 60/40)')
            st.markdown('Alpha is annualized (×12); beta is not annualized. Max drawdown is the largest fall '
                        'of the value of 1 dollar from its previous peak.')

    c1, c2 = st.columns(2, gap='small')
    with c1:
        with card('m_limits', 'Limitations', 'Read before using the results'):
            st.markdown(
                '- **Correlations are ignored:** inverse-volatility weights equalize risk only if the ETFs are '
                'uncorrelated. The three equity-like ETFs move together, so they carry more than their share '
                'of risk.\n'
                '- **Bond-heavy:** the portfolio holds a large share of AGG, so it is exposed to interest-rate '
                'risk. In 2022 stocks and bonds fell together and the strategy lost about as much as in 2008.\n'
                '- **Lower drawdown partly reflects lower risk:** the strategy is less volatile than 60/40. In the '
                'notebook (default settings), a 60/40 scaled down to the strategy\'s volatility (k = 0.80, rest in '
                'T-bills) still had a max drawdown of −26.5% vs −19.1% for the strategy (Calmar 0.26 vs 0.33). '
                'This check uses full-sample volatility (look-ahead) and is not a tradable strategy.\n'
                '- **Past ≠ future:** the results are a backtest over one historical period; volatilities, '
                'correlations and returns can change.\n'
                '- The DTB3 rate is quoted on a discount basis and is used as an annual yield (about 0.04 pp '
                'per year lower on average). Taxes, fees other than trading costs, and market impact are ignored.\n'
                '- **Headlines** in the Crises view are live news for context only; they are not used anywhere '
                'in the backtest.')
    with c2:
        with card('m_source', 'Source code and AI use', 'GitHub'):
            st.markdown(f'Notebook with all calculations: [Data_Backtest.ipynb on GitHub]({NOTEBOOK_URL})')
            st.markdown('Built with AI coding assistance (Claude Code); calculations verified against the '
                        'notebook via `test_consistency.py`.')


# ---------------------------------------------------------------- show the open view
{'home': show_home, 'overview': show_overview, 'endowment': show_endowment, 'builder': show_builder,
 'crises': show_crises, 'methodology': show_methodology}[view]()

# ---------------------------------------------------------------- footer (downloads of the view + disclaimer)
show_footer()
