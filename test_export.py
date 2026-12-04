"""
Tests for export.py (no internet needed).

Run:  pytest test_export.py
"""
import io

import numpy as np
import pandas as pd

import export

TABLE = pd.DataFrame({'Inverse vol': [0.0631, 0.62, np.nan], '60/40': [0.0799, 0.67, -0.3234]},
                     index=['CAGR', 'Sharpe ratio', 'Alpha vs 60/40 (ann.)']).rename_axis('Measure')


def test_excel_keeps_the_numbers_and_labels():
    data = export.excel_bytes({'Performance': TABLE, 'Assumptions': pd.DataFrame({'Value': ['252']}, index=['Window'])})
    back = pd.read_excel(io.BytesIO(data), sheet_name=None, index_col=0)
    assert list(back) == ['Performance', 'Assumptions']
    pd.testing.assert_frame_equal(back['Performance'], TABLE)


def test_pdf_is_created_with_special_characters():
    shown = TABLE.map(lambda x: '–' if pd.isna(x) else f'{x:.2f}'.replace('-', '−'))
    pdf = export.pdf_report(title='Test – report', generated='1 Dec 2026',
                            assumptions={'Sample': 'Dec 2005 – Oct 2026', 'Cap': '≈ 40% σ'},
                            table=shown, sentences=['Max drawdown −19.1% vs −32.3% – “fine” …'],
                            footer='Not investment advice — €0.')
    assert pdf[:5] == b'%PDF-'
    assert 1 <= pdf.count(b'/Type /Page\n') <= 2


def test_latin1_replacements():
    assert export.to_latin1('−5% – σ ≈ 2 · €') == '-5% - sigma approx. 2 - EUR'
    assert export.to_latin1('日本') == '??'          # unknown characters never crash
