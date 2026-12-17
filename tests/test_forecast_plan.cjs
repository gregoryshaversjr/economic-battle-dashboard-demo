const test = require('node:test');
const assert = require('node:assert/strict');
const plan = require('../ui/forecast-plan.js');
const start = '2026-09-22', end = '2026-10-05';
const make = (kind, amount, date=start) => plan.entry({kind, amount, date, confirmed:true}, start, end);

test('card purchase is spending; its payment affects cash without another expense', () => {
  const s = plan.summarize([make('regular_income','500'), make('card_payment','100')]);
  assert.equal(s.delta,40000);
  assert.equal(s.refunds,0);
  const grossModelSpending = 10000;
  assert.equal(grossModelSpending - s.refunds,10000);
});
test('card refunds reduce spending but only cash refunds increase checking cash', () => {
  const s=plan.summarize([make('cash_refund','20.15'),make('card_refund','30.25')]);
  assert.equal(s.refunds,5040);assert.equal(s.delta,2015);
});
test('bonus is explicit and never inferred from historical deposits', () => {
  assert.equal(plan.summarize([]).income,0);
  assert.equal(plan.summarize([make('bonus','12000')]).income,1200000);
});
test('reject unknown dates/types, unconfirmed and malformed amounts', () => {
  for(const amount of ['NaN','Infinity','-2','0','1.001','1e3','9007199254740992']) assert.throws(()=>make('bonus',amount));
  for(const date of ['2026-09-21','2026-10-06','2026-09-31']) assert.throws(()=>make('bonus','10',date));
  assert.throws(()=>make('transfer','10'));
  assert.throws(()=>plan.entry({kind:'bonus',amount:'10',date:start,confirmed:false},start,end));
});


test('uncategorized warnings use share of total, not an unexplained dollar threshold', () => {
  assert.deepEqual(plan.reviewStatus([['Groceries',100],['Other',300]]),{amount:300,total:400,percent:75,priority:true});
  assert.equal(plan.reviewStatus([['Other',100],['Dining',100]]).priority,false);
  assert.equal(plan.reviewStatus([['Other',0],['Dining',0]]).percent,0);
  assert.equal(plan.reviewStatus([['Other',0]]).priority,false);
});
