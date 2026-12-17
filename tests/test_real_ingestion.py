from pathlib import Path
from reportlab.pdfgen import canvas
import pandas as pd
import pytest
from src.real_ingestion import read_boa, read_capital, cents
from src.real_preparation import prepare, continuous_coverage, daily_table


def pdf(path, pages):
    doc=canvas.Canvas(str(path))
    for lines in pages:
        y=760
        for text in lines:
            doc.drawString(30,y,text);y-=16
        doc.showPage()
    doc.save()


def test_boa_continuation_headers_do_not_switch_account(tmp_path):
    path=tmp_path/'bank.pdf'
    common=['Deposits and other additions 100.00','ATM and debit card subtractions -20.00',
            'Other subtractions -5.00','Service fees -1.00','Checks -0.00']
    pdf(path,[['for January 1, 2026 to January 31, 2026','Account number: 0001 0001 0001',
        'Beginning balance on January 1, 2026 $0.00',*common,'Ending balance on January 31, 2026 $74.00',
        'Deposits and other additions','01/02/26 PAYROLL 100.00',
        'ATM and debit card subtractions','01/03/26 Grocery purchase -20.00',
        'Other subtractions','01/04/26 Transfer -5.00','Service fees','01/05/26 Service fee -1.00'],
        ['Account number: 0002 0002 0002','Beginning balance on January 1, 2026 $10.00',
         'Deposits and other additions 5.00','ATM and debit card subtractions -0.00',
         'Other subtractions -3.00','Service fees -0.00','Checks -0.00',
         'Ending balance on January 31, 2026 $12.00','Deposits and other additions','01/06/26 Addition 5.00'],
        ['Account # 0001 0001 0001','Other subtractions','01/07/26 Withdrawal -3.00']])
    rows,audits,coverage,issues=read_boa(path,{})
    assert not issues and all(x['matched'] for x in audits)
    assert rows[-1]['account']=='BOA_02' and len(coverage)==2


def test_capital_amount_sign_interest_and_balance(tmp_path):
    path=tmp_path/'card.pdf'
    pdf(path,[['Apr 1, 2026 - Apr 30, 2026 | 30 days in Billing Cycle',
      'Previous Balance $100.00','Left column Payments - $100.00','Other Credits - $5.00',
      'Transactions + $50.00','Cash Advances + $0.00','Fees Charged + $2.00',
      'Interest Charged + $3.00','New Balance = $50.00'],['Legal page'],[
      'PERSON #1234: Payments, Credits and Adjustments','Apr 2 Apr 3 MOBILE PYMT - $100.00',
      'Apr 3 Apr 4 REFUND - $5.00','PERSON #1234: Transactions','Apr 5 Apr 6 GROCER $50.00',
      'Total Transactions for This Period $50.00','Fees','Apr 10 Apr 11 MEMBER FEE $2.00',
      'Total Fees for This Period $2.00','Interest Charged','Interest Charge on Purchases $3.00',
      'Total Interest for This Period $3.00']])
    rows,audits,_,issues=read_capital(path)
    assert not issues and all(x['matched'] for x in audits)
    assert rows[-1]['date']=='2026-04-30' and rows[-1]['signed_cents']==300
    assert rows[0]['date']=='2026-04-03' # posted rather than transaction date


@pytest.mark.parametrize('value',['NaN','1e3','12oops','1.234','--1.00'])
def test_invalid_amount_rejected(value):
    with pytest.raises(ValueError):cents(value)


def test_duplicates_preserved_and_payments_excluded():
    raw=pd.DataFrame([dict(date='2026-01-02',description='CAPITAL ONE DES:MOBILE PMT',signed_cents=-10000,account='BOA_01',bank='Bank of America',section='other',source_id='a'),
        dict(date='2026-01-02',description='INGLES',signed_cents=-1000,account='BOA_01',bank='Bank of America',section='debit',source_id='b'),
        dict(date='2026-01-02',description='INGLES',signed_cents=-1000,account='BOA_01',bank='Bank of America',section='debit',source_id='c')])
    frame=prepare(raw)
    assert frame.iloc[0].kind=='card_payment'
    assert frame.possible_duplicate.sum()==2
    result=daily_table(frame,pd.Timestamp('2026-01-01'),pd.Timestamp('2026-01-03'))
    assert result.to_numpy().sum()==20 and result.loc['2026-01-01'].sum()==0


def test_missing_coverage_is_not_zero_filled():
    coverage=pd.DataFrame([dict(account='a',start='2026-01-01',end='2026-01-31'),dict(account='a',start='2026-02-02',end='2026-02-28')])
    with pytest.raises(ValueError,match='gap'):continuous_coverage(coverage)


def test_user_income_confirmation_guards_source_facts():
    from src.real_preparation import apply_income_confirmations
    frame=prepare(pd.DataFrame([dict(date='2026-01-02',description='EMPLOYER',signed_cents=10000,account='BOA_01',bank='Bank of America',section='deposits',source_id='bonus')]))
    confirmed=dict(source_id='bonus',date='2026-01-02',signed_cents=10000,income_subtype='annual_bonus',confirmed_by='user')
    result=apply_income_confirmations(frame,[confirmed])
    assert result.iloc[0].human_confirmation and not result.iloc[0].needs_review
    assert result.iloc[0].income_subtype=='annual_bonus' and result.iloc[0].kind=='income'
    assert daily_table(result,pd.Timestamp('2026-01-01'),pd.Timestamp('2026-01-03')).to_numpy().sum()==0
    for changed in [dict(signed_cents=9999),dict(source_id='missing'),dict(date='2026-01-03'),dict(confirmed_by='ai')]:
        with pytest.raises(ValueError):apply_income_confirmations(frame,[{**confirmed,**changed}])
