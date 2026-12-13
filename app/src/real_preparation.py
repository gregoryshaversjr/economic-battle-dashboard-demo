"""Explicit, auditable heuristic classification; never presented as human review."""
import re
import pandas as pd
from .transactions import CATEGORIES, TYPES

CATEGORY_RULES = [
    ('Shopping', r'BEST BUY'),
    ('Housing', r'\bRENT\b|PROPERTY MGMT|APARTMENT|\bADT\b|HOME SECURITY'),
    ('Utilities', r'VERIZON|SPECTRUM|DUKE ?ENERGY|SPARTANBURG WATE|PIEDMONT|ELECTRIC|WATER DIST|INTERNET|UTILITY'),
    ('Groceries', r'INSTACART|FOOD ?LION|INGLES|PUBLIX|ALDI|KROGER|WHOLE ?FOODS|TRADER JOE|FRESH MARKET|WM SUPERCENTER|COSTCO|WAL.?MART|WALMART|SAMSCLUB|SAM.S CLUB'),
    ('Transport', r'SHELL OIL|MURPHY|EXXON|CHEVRON|\bQT\b|QUIKTRIP|CIRCLE K|CARWASH|CAR WASH|PARKING|AMERICAN AIR|COT\*FLT|LYFT|UBER(?!.*EATS)'),
    ('Dining', r'UBER.*EATS|DOORDASH|\bDD \*|RESTAURANT|SMOOTHIE|CHIPOTLE|STARBUCKS|DUNKIN|MCDONALD|CHICK.?FIL|WENDY|GUTHRIE|WINGSTOP|ZAXBY|CORRAL|THAI|RAMEN|DELI|PIZZA|COFFEE|PANERA|TACO|BURGER|BURGAR|BISCUIT|WAFFLE|BOJANGLE|POPEYE|KFC|BULGOGI|CHILI.S|TEXAS ROADHOUSE'),
]
CARD_PAYMENT = re.compile(r'BEST BUY.*DES:PAYMENT|MOBILE BANKING PAYMENT TO CRD|FNBO|CAPITAL ONE.*(?:PYMT|PMT|PAYMENT|DES:)|AMERICAN EXPRESS|AMEX.*(?:PAYMENT|EPAY)|DISCOVER.*(?:PAYMENT|DES:)|CHASE.*(?:PAYMENT|CREDIT)|CITI.*(?:PAYMENT|AUTOPAY)',re.I)
TRANSFER = re.compile(r'KEEP\s*THE\s*CHANGE|KEEPTHECHANGE|ONLINE BANKING TRANSFER|AUTOMATIC TRANSFER|OVERDRAFT PROTECTION|ZELLE|CASH APP|VENMO|WIRE TYPE|PAYPAL.*TRANSFER|PRINCIPAL-ICS|\bLPL\b|SAVINGS TRANSFER',re.I)
DEBT = re.compile(r'AFFIRM|SEZZLE|KLARNA|AFTERPAY|SALLIE MAE|PEOPLES SAV BANK|\bHMF\b|LOAN PAYMENT|MORTGAGE|UNITEDWHOLESALE|SOFI BANK|NAVIENT',re.I)


def classify_row(row):
    text=str(row['description']).upper(); amount=int(row['signed_cents']); bank=row['bank']; section=row['section']
    note=''; needs_review=False
    if section in {'fees','interest'}:
        kind='fee';category='Fees';note='Statement fee/interest section; interest treated as financing fee'
    elif CARD_PAYMENT.search(text) or (bank=='Capital One' and section=='credits' and re.search(r'PYMT|PMT|PAYMENT',text)):
        kind='card_payment';category='Shopping' if 'BEST BUY' in text else 'Other';note='Credit-card payment excluded to avoid double counting; Best Buy uses Shopping per user policy'
    elif TRANSFER.search(text):
        kind='transfer';category='Other';note='Transfer/investment or person-to-person payment; consumption unknown'
    elif DEBT.search(text):
        kind='withdrawal';category='Other';note='Debt/installment cash outflow excluded; underlying purchase timing unavailable';needs_review=True
    elif re.search(r'ATM |ATM$|CASH WITHDRAW|CASH ADVANCE|WITHDRWL|FX ORDER',text):
        kind='withdrawal';category='Other';note='Cash withdrawal excluded; use of cash unknown'
    elif bank=='Bank of America' and amount>0:
        if re.search(r'REFUND|REVERSAL|RETURN|CASHREWARD',text):kind='refund';note='Refund/reversal excluded from gross expense target'
        else:kind='income';note='Positive bank addition classified as income; verify nonpayroll deposits';needs_review=not bool(re.search(r'PAYR PAYMENT|PAYROLL|DIRECT DEP|TAX REFUND',text))
        category='Other'
    elif bank!='Bank of America' and amount<0:
        kind='refund';category='Other';note='Negative credit-card charge classified as refund/credit'
    else:
        kind='purchase';category=next((name for name,pattern in CATEGORY_RULES if re.search(pattern,text)),'Other')
        note='Merchant rule; mixed retailers use a single approximate category' if category!='Other' else 'Unresolved merchant category retained as Other'
        needs_review=category=='Other' or section=='other' or bool(re.search(r'COSTCO|WAL.?MART|AMAZON|SAMSCLUB',text))
    return dict(kind=kind,category=category,amount=abs(amount)/100,classification_rule=note,needs_review=needs_review)


def prepare(raw):
    if raw.empty:raise ValueError('No source transactions')
    if raw.source_id.duplicated().any():raise ValueError('Same source record imported twice')
    frame=raw.copy()
    for col in ['kind','category','amount','classification_rule','needs_review']:
        frame[col]=[classify_row(r)[col] for r in raw.to_dict('records')]
    key=['date','description','signed_cents','account']
    frame['possible_duplicate']=frame.duplicated(key,keep=False)
    # Preserve equal-value legitimate repeats; original PDF totals reconcile with all rows.
    frame['duplicate_action']=frame.possible_duplicate.map({True:'retained; distinct source rows; requires review',False:'none'})
    if frame.date.isna().any() or not pd.to_datetime(frame.date,format='%Y-%m-%d',errors='coerce').notna().all():raise ValueError('Invalid date')
    if not frame.category.isin(CATEGORIES).all():raise ValueError('Unknown category')
    return frame


def apply_income_confirmations(frame, confirmations):
    """Apply user-confirmed income labels only, guarding immutable source facts."""
    result = frame.copy()
    result['income_subtype'] = ''
    result['human_confirmation'] = False
    seen = set()
    for item in confirmations:
        source_id = item['source_id']
        if source_id in seen:
            raise ValueError('Duplicate income confirmation')
        seen.add(source_id)
        match = result.index[result.source_id == source_id]
        if len(match) != 1:
            raise ValueError('Income confirmation does not identify exactly one source row')
        index = match[0]
        row = result.loc[index]
        if row['date'] != item['date'] or int(row.signed_cents) != item['signed_cents']:
            raise ValueError('Income confirmation differs from original source facts')
        if row.kind != 'income' or item['income_subtype'] not in {'annual_bonus', 'settlement', 'regular_income', 'other_income'}:
            raise ValueError('Unsupported income confirmation')
        if item.get('confirmed_by') != 'user':
            raise ValueError('Income confirmation must record user verification')
        result.loc[index, ['income_subtype', 'human_confirmation', 'needs_review']] = [item['income_subtype'], True, False]
        result.loc[index, 'classification_rule'] = 'User-confirmed income: ' + item['income_subtype']
    return result


def continuous_coverage(coverage):
    spans={}
    for account,group in coverage.groupby('account'):
        ordered=group.sort_values('start')
        start=pd.Timestamp(ordered.iloc[0].start);end=pd.Timestamp(ordered.iloc[0].end)
        for row in ordered.iloc[1:].itertuples():
            if pd.Timestamp(row.start)>end+pd.Timedelta(days=1):raise ValueError(f'Coverage gap for {account}')
            if pd.Timestamp(row.start)<=end:raise ValueError(f'Overlapping source coverage for {account}')
            end=max(end,pd.Timestamp(row.end))
        spans[account]=(start,end)
    if not spans:raise ValueError('No statement-backed coverage')
    start=max(s[0] for s in spans.values());end=min(s[1] for s in spans.values())
    if start>end:raise ValueError('No shared account coverage')
    return start,end,spans


def daily_table(frame,start,end):
    dates=pd.date_range(start,end,freq='D')
    selected=frame[frame.kind.isin(['purchase','fee']) & frame.date.between(str(start.date()),str(end.date()))]
    values=selected.assign(date=pd.to_datetime(selected.date)).pivot_table(index='date',columns='category',values='signed_cents',aggfunc=lambda x:abs(x).sum())
    return values.reindex(index=dates,columns=CATEGORIES).fillna(0).astype(float)/100


def apply_category_confirmations(frame, confirmations):
    """Apply source-linked categories explicitly verified by the user."""
    result=frame.copy()
    seen=set()
    for item in confirmations:
        key=item['source_id']
        if key in seen:raise ValueError('Duplicate category confirmation')
        seen.add(key)
        matches=result.index[result.source_id==key]
        if len(matches)!=1:raise ValueError('Category confirmation source missing or ambiguous')
        index=matches[0];row=result.loc[index]
        if row['date']!=item['date'] or int(row.signed_cents)!=item['signed_cents']:raise ValueError('Category confirmation differs from source facts')
        if item.get('confirmed_by')!='user' or item['category'] not in CATEGORIES:raise ValueError('Invalid category confirmation')
        kind=item.get('kind',row.kind)
        if kind not in TYPES:raise ValueError('Invalid confirmed transaction type')
        result.loc[index,'kind']=kind
        result.loc[index,'category']=item['category']
        result.loc[index,'classification_rule']='User-confirmed: '+item['detail']
        result.loc[index,'human_confirmation']=True
        result.loc[index,'needs_review']=False
    return result
