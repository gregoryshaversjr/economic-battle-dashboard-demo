"""Temporary statement analysis; never writes to the shared demo database."""
import base64
import binascii
import json
from pathlib import Path
import tempfile
import pandas as pd
import pdfplumber
from .real_ingestion import read_boa, read_capital
from .real_preparation import prepare, continuous_coverage
from .service import analyze

MAX_FILES = 12
MAX_BYTES = 4_000_000


def analyze_pdfs(payload):
    if not isinstance(payload, dict) or payload.get('confirmed') is not True:
        raise ValueError('Confirm that you want these PDFs processed and that account coverage is complete.')
    files = payload.get('files')
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
        raise ValueError('Choose between 1 and 12 statement PDFs.')
    raw, audits, coverage, accounts, seen = [], [], [], {}, set()
    total_bytes = total_pages = 0
    with tempfile.TemporaryDirectory(prefix='statement-upload-') as folder:
        for index, item in enumerate(files):
            if not isinstance(item, dict) or not isinstance(item.get('data'), str):
                raise ValueError('Invalid PDF upload.')
            try:
                content = base64.b64decode(item['data'], validate=True)
            except (ValueError, binascii.Error):
                raise ValueError('Invalid PDF upload.') from None
            total_bytes += len(content)
            if total_bytes > MAX_BYTES:
                raise ValueError('Choose PDFs totaling no more than 4 MB.')
            if not content.startswith(b'%PDF-'):
                raise ValueError('Only PDF files are accepted.')
            import hashlib
            digest = hashlib.sha256(content).digest()
            if digest in seen:
                raise ValueError('The same PDF was selected more than once.')
            seen.add(digest)
            path = Path(folder) / f'statement-{index}.pdf'
            path.write_bytes(content)
            try:
                with pdfplumber.open(path) as pdf:
                    total_pages += len(pdf.pages)
                    if total_pages > 60:
                        raise ValueError('Choose no more than 60 PDF pages in total.')
                    text = pdf.pages[0].extract_text() or ''
                    full_text = '\n'.join(page.extract_text() or '' for page in pdf.pages)
                if 'Account number:' in text and 'Beginning balance on ' in text:
                    rows, checks, spans, issues = read_boa(path, accounts)
                elif 'days in Billing Cycle' in text and 'Previous Balance' in text:
                    rows, checks, spans, issues = read_capital(path)
                elif 'budget' in full_text.lower():
                    if len(files)!=1:
                        raise ValueError('Upload one personal budget PDF at a time; do not mix it with bank statements.')
                    from .budget_pdf import parse_budget
                    return parse_budget(full_text,payload.get('budget_month'))
                else:
                    raise ValueError('Unsupported PDF layout. Use text-based Bank of America checking or Capital One statements. For a personal budget, include a Budget heading, labeled amounts and choose a budget month. Scanned PDFs are not supported.')
            except ValueError:
                raise
            except Exception:
                raise ValueError('PDF could not be read. Use an unencrypted, text-based supported statement.') from None
            if issues or not rows or not checks or not all(c['matched'] for c in checks):
                raise ValueError('Statement totals or transaction rows do not match. Analysis was blocked; check the original PDF.')
            raw.extend(rows);audits.extend(checks);coverage.extend(spans)
            if len(raw) > 10000:
                raise ValueError('Choose statements with no more than 10,000 transactions.')
        start, end, _ = continuous_coverage(pd.DataFrame(coverage))
        frame = prepare(pd.DataFrame(raw))
        if frame.possible_duplicate.any():
            raise ValueError('Possible duplicate transactions detected. Check for overlapping statements or duplicate records before retrying.')
        table = frame[['date','description','amount','account','kind','category']]
        result = analyze({'mode':'csv','csv':table.to_csv(index=False),
                          'start':start.date().isoformat(),'end':end.date().isoformat(),
                          'reviewed':True,'synthetic':False})
        result['meta'].update(source='pdf_upload', label='Uploaded statements - categories need review',
                              reconciliation_checks=len(audits),reconciliation_passed=len(audits),
                              classification_review_rows=int(frame.needs_review.sum()),
                              temporary_upload=True)
        return result


if __name__ == '__main__':
    import sys
    try:
        print(json.dumps({'result':analyze_pdfs(json.load(sys.stdin))},allow_nan=False))
    except ValueError as exc:
        print(json.dumps({'error':str(exc)}))
    except Exception:
        print(json.dumps({'error':'PDF analysis could not finish. Try supported, unencrypted statements.'}))
