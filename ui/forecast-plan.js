/* Planning arithmetic only. Never used as training features or scored predictions. */
(function (root) {
  'use strict';
  const kinds = Object.freeze({
    regular_income: 'Regular income', bonus: 'Bonus income',
    cash_refund: 'Refund to checking', card_refund: 'Refund to credit card',
    checking_purchase: 'Purchase paid from checking', checking_fee: 'Checking fee',
    card_payment: 'Credit-card payment from checking'
  });
  function validDate(value) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const date = new Date(value + 'T00:00:00Z');
    return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
  }
  function entry(input, start, end) {
    if (!validDate(start) || !validDate(end) || start > end) throw Error('Invalid forecast window.');
    if (!validDate(input.date) || input.date < start || input.date > end) throw Error('Choose a date inside the displayed forecast window.');
    if (!Object.hasOwn(kinds, input.kind)) throw Error('Choose a supported planning type.');
    if (input.confirmed !== true) throw Error('Confirm the date and amount for this scenario.');
    const value = String(input.amount);
    if (!/^\d+(\.\d{1,2})?$/.test(value)) throw Error('Enter a positive amount with at most two decimal places.');
    const cents = Math.round(Number(value) * 100);
    if (!Number.isSafeInteger(cents) || cents <= 0) throw Error('Enter a positive, finite amount.');
    return {date: input.date, kind: input.kind, cents};
  }
  function summarize(entries) {
    const sums = Object.fromEntries(Object.keys(kinds).map(key => [key, 0]));
    for (const row of entries) {
      if (!Object.hasOwn(kinds, row.kind) || !Number.isSafeInteger(row.cents) || row.cents <= 0) throw Error('Invalid planning entry.');
      sums[row.kind] += row.cents;
      if (!Number.isSafeInteger(sums[row.kind])) throw Error('Planning total is too large.');
    }
    const income = sums.regular_income + sums.bonus;
    const outgoing = sums.checking_purchase + sums.checking_fee + sums.card_payment;
    const refunds = sums.cash_refund + sums.card_refund;
    const delta = income + sums.cash_refund - outgoing;
    if (![income, outgoing, refunds, delta].every(Number.isSafeInteger)) throw Error('Planning total is too large.');
    return {sums, income, outgoing, refunds, delta, count: entries.length};
  }
  function reviewStatus(items) {
    const positive = items.map(([category, amount]) => [category, Number(amount)])
      .filter(([, amount]) => Number.isFinite(amount) && amount > 0);
    const total = positive.reduce((sum, [, amount]) => sum + amount, 0);
    const amount = positive.filter(([category]) => category === 'Other').reduce((sum, [, value]) => sum + value, 0);
    const share = total ? amount / total : 0;
    return {amount, total, percent: Number((share * 100).toFixed(1)), priority: amount > 0 && share > 0.5};
  }
  const api = Object.freeze({kinds, entry, summarize, reviewStatus});
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.BattlePlan = api;
})(typeof window === 'undefined' ? this : window);
