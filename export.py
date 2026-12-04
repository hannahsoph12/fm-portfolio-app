"""
Files for the download buttons of the app: Excel workbooks and a short PDF report.
Only formatting happens here; all numbers come from core.py through app.py.
"""
import io

import pandas as pd
from fpdf import FPDF

# fpdf2's built-in fonts only know Latin-1 characters: replace the others with plain text
PLAIN = {'–': '-', '—': '-', '−': '-', '≈': 'approx.', 'σ': 'sigma', '€': 'EUR', '’': "'", '‘': "'",
         '“': '"', '”': '"', '…': '...', '×': 'x', '≠': 'not equal to', '·': '-', ' ': ' '}


def to_latin1(text):
    text = str(text)
    for old, new in PLAIN.items():
        text = text.replace(old, new)
    return text.encode('latin-1', errors='replace').decode('latin-1')   # anything else becomes "?"


def excel_bytes(sheets):
    # sheets: {"Sheet name": DataFrame} -> one .xlsx file in memory
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=name[:31])                    # Excel allows 31 characters
    return buffer.getvalue()


def pdf_report(title, generated, assumptions, table, sentences, footer):
    """1-2 page PDF: title, date, assumptions, a table (already formatted as text) and a few sentences."""
    pdf = FPDF(orientation='P', unit='mm', format='A4')
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font('Helvetica', 'B', 16)
    pdf.multi_cell(0, 8, to_latin1(title), new_x='LMARGIN', new_y='NEXT')
    pdf.set_font('Helvetica', '', 9)
    pdf.set_text_color(100, 100, 100)
    pdf.cell(0, 6, to_latin1(f'Generated {generated}'), new_x='LMARGIN', new_y='NEXT')
    pdf.set_text_color(0, 0, 0)

    pdf.ln(3)
    pdf.set_font('Helvetica', 'B', 11)
    pdf.cell(0, 7, 'Assumptions', new_x='LMARGIN', new_y='NEXT')
    pdf.set_font('Helvetica', '', 9)
    for key, value in assumptions.items():
        pdf.cell(60, 5, to_latin1(key))
        pdf.cell(0, 5, to_latin1(value), new_x='LMARGIN', new_y='NEXT')

    pdf.ln(3)
    pdf.set_font('Helvetica', 'B', 11)
    pdf.cell(0, 7, 'Performance measures (monthly data, net of costs)', new_x='LMARGIN', new_y='NEXT')
    pdf.set_font('Helvetica', '', 9)
    with pdf.table(col_widths=[2] + [1] * len(table.columns), text_align=['LEFT'] + ['RIGHT'] * len(table.columns),
                   line_height=5.5, first_row_as_headings=True) as pdf_table:
        header = pdf_table.row()
        for cell in [''] + list(table.columns):
            header.cell(to_latin1(cell))
        for idx, row in table.iterrows():
            r = pdf_table.row()
            r.cell(to_latin1(idx))
            for value in row:
                r.cell(to_latin1(value))

    pdf.ln(4)
    pdf.set_font('Helvetica', 'B', 11)
    pdf.cell(0, 7, 'Interpretation', new_x='LMARGIN', new_y='NEXT')
    pdf.set_font('Helvetica', '', 10)
    for sentence in sentences:
        pdf.multi_cell(0, 5.5, to_latin1(sentence), new_x='LMARGIN', new_y='NEXT')
        pdf.ln(1)

    pdf.ln(3)
    pdf.set_font('Helvetica', 'I', 8)
    pdf.set_text_color(100, 100, 100)
    pdf.multi_cell(0, 4.5, to_latin1(footer), new_x='LMARGIN', new_y='NEXT')
    return bytes(pdf.output())
