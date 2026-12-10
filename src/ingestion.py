"""Conservative PDF adapter for a documented normalized statement export only."""
import re
from io import BytesIO
import pandas as pd
import pdfplumber

PATTERN = re.compile(r'^(\d{4}-\d{2}-\d{2})\s*\|\s*(.+?)\s*\|\s*(\d+(?:\.\d{2})?)\s*\|\s*(\w+)\s*\|\s*([^|]+?)\s*$')


def read_pdf(data):
    rows, unmatched = [], []
    with pdfplumber.open(BytesIO(data)) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            text = page.extract_text() or ''
            if not text.strip():
                unmatched.append({'page': number, 'line': '[No extractable text: OCR required]'})
            for line in text.splitlines():
                match = PATTERN.fullmatch(line.strip())
                if match:
                    date, description, amount, kind, account = match.groups()
                    rows.append(dict(date=date, description=description, amount=amount,
                                     kind=kind, account=account))
                else:
                    unmatched.append({'page': number, 'line': line})
    if not rows:
        raise ValueError('No supported rows. Use reviewed normalized CSV; scanned or bank-specific PDFs need an adapter.')
    return pd.DataFrame(rows), pd.DataFrame(unmatched)
