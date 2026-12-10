"""Small HTML renderers. Escape all data before inserting it into markup."""
from html import escape


def safe(value):
    return escape(str(value), quote=True)


def cards(items):
    return '<div class="cards">' + ''.join(
        f'<article class="panel {"accent" if i != 1 else "pink"}">'
        f'<div class="label">{safe(label)}</div><div class="amount">{safe(value)}</div>'
        f'<small>{safe(note)}</small></article>'
        for i, (label, value, note) in enumerate(items)) + '</div>'


def bars(values):
    maximum = max([float(value) for _, value in values] + [1.0])
    return '<div class="bars">' + ''.join(
        f'<div class="bar-row"><div class="bar-head"><span>{safe(label)}</span>'
        f'<strong>${float(value):,.2f}</strong></div><div class="track">'
        f'<div class="fill" style="width:{max(0, min(100, float(value)/maximum*100)):.2f}%"></div>'
        '</div></div>' for label, value in values) + '</div>'


def ledger(rows):
    return '<div class="ledger">' + ''.join(
        f'<div class="ledger-row"><div class="ledger-date">{safe(date)}</div>'
        f'<div><div class="ledger-name">{safe(title)}</div>'
        f'<div class="ledger-detail">{safe(detail)}</div></div>'
        f'<div class="ledger-value">{safe(value)}</div></div>'
        for date, title, detail, value in rows) + '</div>'
