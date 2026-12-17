import pandas as pd
import pytest
from src.document_import import propose,analyze_review

def test_other_bank_proposals_and_all_models():
 text='Cedar Community Bank\nStatement period 01/01/2026 to 04/30/2026\nDate Description Withdrawal Balance\n'
 text+='\n'.join(f'{d.strftime("%m/%d/%Y")} Grocery store 10.00 900.00' for d in pd.date_range('2026-01-01','2026-04-30'))
 review=propose(text)
 assert review['review_required'] and len(review['records'])==120
 assert review['records'][0]['amount']==10 and review['coverage_start']=='2026-01-01'
 payload={'review_records':review['records'],'start':review['coverage_start'],'end':review['coverage_end'],'review_confirmed':True}
 answer=analyze_review(payload)
 assert answer['meta']['gross_expenses']==1200
 assert len({r['model'] for r in answer['metrics']})==3
 assert answer['meta']['test_windows']==3
 assert next(r for r in answer['forecasts'] if r['category']=='Household total')['Random forest']==140
 with pytest.raises(ValueError):analyze_review({**payload,'review_confirmed':False})

def test_review_corrections_change_results():
 review=propose('Other Bank\nStatement period 01/01/2026 to 04/30/2026\n01/02/2026 Grocery 10.00\n04/30/2026 Grocery 10.00')
 review['records'][0]['amount']=99
 answer=analyze_review({'review_records':review['records'],'start':'2026-01-01','end':'2026-04-30','review_confirmed':True})
 assert answer['meta']['gross_expenses']==109

def test_review_budget():
 result=analyze_review({'review_confirmed':True,'review_kind':'budget','budget_month':'2026-05','review_records':[{'description':'Salary','amount':'4000','kind':'income'},{'description':'Rent','amount':'1200','kind':'expense'}]})
 assert result['meta']['income']==4000 and result['meta']['gross_expenses']==1200


def test_real_image_only_pdf_ocr_and_models():
 from pathlib import Path
 import shutil
 from src.document_import import read_document
 if not shutil.which('tesseract'):pytest.skip('Tesseract OCR executable required')
 path=Path(__file__).parent/'fixtures/ocr/OTHER_BANK_SCANNED_STATEMENT.pdf'
 import pdfplumber
 with pdfplumber.open(path) as pdf:assert not (pdf.pages[0].extract_text() or '').strip()
 text,ocr=read_document(path);assert ocr
 review=propose(text,ocr)
 assert len(review['records'])==120
 answer=analyze_review({'review_records':review['records'],'start':review['coverage_start'],'end':review['coverage_end'],'review_confirmed':True})
 assert answer['meta']['gross_expenses']==1200 and len({r['model'] for r in answer['metrics']})==3
