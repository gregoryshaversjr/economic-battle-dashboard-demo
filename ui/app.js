/* Custom frontend with local Python analysis; saved synthetic snapshot is a labeled fallback. */
(() => {
  'use strict';
  const root = document.getElementById('eb-concept');
  const apiBase = location.port === '5500' && ['127.0.0.1','localhost'].includes(location.hostname) ? 'http://127.0.0.1:8765' : '';
  const importPage = document.body.dataset.page === 'import';
  let data = window.BATTLE_DEMO;
  data.meta = {label:'Saved synthetic preview', synthetic:true, source:'snapshot', coverage_start:'2026-01-01', coverage_end:'2026-09-30', forecast_start:'2026-10-01', forecast_end:'2026-10-14', covered_days:273, transaction_count:data.transactions.length, test_windows:data.audit.length, training_examples:232, gross_expenses:24497.44};
  const dateLabel = value => new Date(value + 'T00:00:00Z').toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'});
  const coverageLabel = () => dateLabel(data.meta.coverage_start) + ' – ' + dateLabel(data.meta.coverage_end);
  const forecastLabel = () => dateLabel(data.meta.forecast_start) + ' – ' + dateLabel(data.meta.forecast_end);
  const datasetNotice = () => data.meta.source==='budget_pdf'?'Your monthly plan: review extracted amounts. This is not historical spending or a tested forecast.':data.meta.synthetic ? 'Sample data: fictional transactions. These results do not show how well forecasts work for your finances.' : 'Your statements: some categories still need review. No live bank connection.';
  const datasetLabel = () => data.meta.synthetic ? 'Sample data · fictional transactions' : 'Your statements · review needed';
  const models = ['Recent average', 'Linear regression', 'Random forest'];
  const keys = {baseline: models[0], linear: models[1], forest: models[2]};
  let selected = models[2], view = 'command', page = 1, search = '', kind = 'All types';
  const money = value => new Intl.NumberFormat('en-US', {style:'currency', currency:'USD'}).format(Number(value));
  const escape = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let planEntries = [];
  const categoryLabel = category => category === 'Other' ? 'Spending — uncategorized' : (category === 'Household total' ? 'All categories' : category);
  const modelNote = model => ({'Recent average':'Based on recent spending','Linear regression':'Uses spending and calendar patterns','Random forest':'Combines predictions from multiple decision trees'})[model];
  const kindLabel = kind => ({purchase:'Purchase',fee:'Fee',income:'Income',transfer:'Transfer',card_payment:'Card payment',refund:'Refund',withdrawal:'Withdrawal / installment'})[kind] || kind;
  const rowCategory = row => row.category === 'Other' && !['purchase','fee'].includes(row.kind) ? 'Not categorized' : categoryLabel(row.category);
  const total = model => Number(data.forecasts.find(row => row.category === 'Household total')[model]);
  const metric = (model, category = 'Household total') => data.metrics.find(row => row.model === model && row.category === category);
  const cards = items => `<div class="summaries">${items.map(([label,value,note])=>`<article class="stat"><div class="label">${escape(label)}</div><div class="value">${escape(value)}</div><div class="muted">${escape(note)}</div></article>`).join('')}</div>`;
  const title = (code, name, description) => `<header class="page-title"><div class="eyebrow">YOUR MONEY</div><h1>${escape(name)}</h1><div class="muted">${escape(description)}</div></header><div class="notice">${escape(datasetNotice())}</div>`;
  function bars(items) {
    const maximum = Math.max(1, ...items.map(item => Number(item[1])));
    const review=window.BattlePlan.reviewStatus(items);
    return `<div class="bars">${items.map(([label,value])=>{
      const flagged=label==='Other' && Number(value)>0;
      return `<div class="bar${flagged?' bar--review':''}${flagged&&review.priority?' bar--priority':''}"><div class="bar-label"><span>${escape(categoryLabel(label))}${flagged?'<span class="review-badge">Needs review</span>':''}</span><span>${money(value)}</span></div><div class="track"><div class="fill" style="width:${Math.max(0, Number(value)/maximum*100)}%"></div></div>${flagged?`<div class="review-note">${review.percent}% of this total needs a specific category.${review.priority?' More than half is uncategorized — review these transactions first.':''}</div>`:''}</div>`;
    }).join('')}</div>`;
  }
  const modelSelect = () => `<label>Forecast method<select id="model-select">${models.map(model=>`<option${model===selected?' selected':''}>${escape(model)}</option>`).join('')}</select></label>`;
  function forecastBars() {return bars(data.forecasts.filter(row=>row.category!=='Household total').map(row=>[row.category,Number(row[selected])]));}
  function updateOverview() {
    root.querySelectorAll('[data-total]').forEach(el => el.textContent = money(total(selected)));
    root.querySelector('[data-model-name]').textContent = selected + ' forecast';
    root.querySelectorAll('[data-model]').forEach(button => button.setAttribute('aria-pressed', String(keys[button.dataset.model] === selected)));
    root.querySelector('[data-bars]').innerHTML = forecastBars();
  }
  function forecast() {
    return title('02','Spending forecast',forecastLabel() + ' · Expected spending for these 14 days') +
      cards(models.map(model=>[model,money(total(model)),'Before refunds · includes fees'])) +
      `<section class="panel"><div class="panel-head"><h2>Expected spending by category</h2><span class="idx">NEXT 14 DAYS</span></div><div class="controls">${modelSelect()}</div><div id="forecast-bars">${forecastBars()}</div><div class="foot">Spending — uncategorized is one part of your total, not an extra charge. Red means the category needs review; it does not mean the purchase was unnecessary.</div></section>`+
      `<section class="panel section-gap"><h2>Expected spending after planned refunds</h2><div id="net-spending" aria-live="polite"></div><div class="foot">Expected spending minus the refunds you add below. These refunds are planning assumptions, not predictions. Income is shown separately.</div></section>`+
      `<section class="panel section-gap"><h2>Money in &amp; out</h2><p class="muted">${escape(forecastLabel())}. Add dated amounts you can confirm for this plan. Past bonuses and refunds are never automatically repeated.</p>
      <form id="cashflow-form"><div class="controls"><label>Date<input id="plan-date" type="date" min="${escape(data.meta.forecast_start)}" max="${escape(data.meta.forecast_end)}" value="${escape(data.meta.forecast_start)}" required></label><label>Money coming in or going out<select id="plan-kind">${Object.entries(window.BattlePlan.kinds).map(([key,label])=>`<option value="${key}">${escape(label)}</option>`).join('')}</select></label><label>Amount ($)<input id="plan-amount" type="number" min="0.01" step="0.01" required></label></div>
      <label class="plan-confirm"><input id="plan-confirmed" type="checkbox" required> I confirm this date and amount for my plan.</label><button class="action" type="submit">Add to plan</button></form>
      <p id="plan-message" class="muted" role="status"></p><div id="plan-entries"></div><div id="cashflow-summary" aria-live="polite"></div>
      <div class="foot">Based only on the entries you add. This is not your account balance. Income and checking refunds add money; checking purchases, fees and card payments take money out. Credit-card refunds reduce spending and card debt, not checking cash. Paying a card does not count the purchase twice. Entries reset when you reload or change data. Cash withdrawals, installments and transfers are not included while their treatment is being decided.</div></section>`;
  }
  function scenario() {
    const summary=window.BattlePlan.summarize(planEntries);
    document.getElementById('net-spending').innerHTML=cards(models.map(model=>[model,money(total(model)-summary.refunds/100),summary.refunds?'After planned refunds of '+money(summary.refunds/100):'No planned refunds added']));
    document.getElementById('plan-entries').innerHTML=planEntries.map((row,index)=>`<div class="row"><span class="date">${escape(row.date)}</span><span>${escape(window.BattlePlan.kinds[row.kind])}<small>${money(row.cents/100)}</small></span><button type="button" class="action" data-remove-plan="${index}" aria-label="Remove ${escape(window.BattlePlan.kinds[row.kind])} on ${escape(row.date)}">Remove</button></div>`).join('');
    document.querySelectorAll('[data-remove-plan]').forEach(button=>button.addEventListener('click',()=>{planEntries.splice(Number(button.dataset.removePlan),1);scenario()}));
    document.getElementById('cashflow-summary').innerHTML=summary.count?cards([
      ['Expected money in',money(summary.income/100),'Includes bonus: '+money(summary.sums.bonus/100)],
      ['Expected money out',money(summary.outgoing/100),'Checking purchases, fees and card payments'],
      ['Expected change in checking',money(summary.delta/100),'Includes checking refunds: '+money(summary.sums.cash_refund/100)]
    ]):'<p class="notice">Add expected income, refunds or payments to see your planned checking change. No amounts have been assumed.</p>';
  }
  function setupPlan() {
    document.getElementById('cashflow-form').addEventListener('submit',event=>{
      event.preventDefault();
      const message=document.getElementById('plan-message');
      try {
        const row=window.BattlePlan.entry({date:document.getElementById('plan-date').value,kind:document.getElementById('plan-kind').value,amount:document.getElementById('plan-amount').value,confirmed:document.getElementById('plan-confirmed').checked},data.meta.forecast_start,data.meta.forecast_end);
        window.BattlePlan.summarize([...planEntries,row]);
        planEntries.push(row);scenario();message.textContent='Added to your plan. This does not change the spending forecasts or their past test results.';
        document.getElementById('plan-amount').value='';document.getElementById('plan-confirmed').checked=false;
      } catch(error) {message.textContent=error.message;}
    });
    scenario();
  }
  function spending() {
    const totals = {}, daily = {}, halves = {'Days 1–15':0,'Days 16–end':0};
    data.transactions.filter(row=>['purchase','fee'].includes(row.kind)).forEach(row=>{totals[row.category]=(totals[row.category]||0)+Number(row.amount);const part=Number(row.date.slice(-2))<=15?'Days 1–15':'Days 16–end';halves[part]+=Number(row.amount);daily[row.date]=(daily[row.date]||0)+Number(row.amount)});
    const refunds=data.transactions.filter(row=>row.kind==='refund').reduce((sum,row)=>sum+Number(row.amount),0);
    return title('03','Spending breakdown',coverageLabel() + ' · statement dates')+
      cards([['Spending before refunds',money(Object.values(totals).reduce((a,b)=>a+b,0)),'Purchases + fees'],['Refunds received',money(refunds),'From these statement dates'],['Spending after refunds',money(Object.values(totals).reduce((a,b)=>a+b,0)-refunds),'Spending before refunds minus refunds received']])+
      `<section class="panel section-gap"><h2>Income received</h2>${cards([['Total income',money(data.transactions.filter(row=>row.kind==='income').reduce((sum,row)=>sum+Number(row.amount),0)),'Income is separate from spending'],...(data.meta.income_summary?[['Annual bonus',money(data.meta.income_summary.confirmed_annual_bonus),'Not treated as regular pay'],['Settlement payment',money(data.meta.income_summary.confirmed_settlement),'One-time income']]:[])])}<div class="foot">Past income does not guarantee future income. Add a future bonus or refund only when you can confirm its date and amount on Spending forecast.</div></section><div class="grid section-gap"><section class="panel"><h2>Where your money went</h2>${bars(Object.entries(totals).sort((a,b)=>b[1]-a[1]))}</section><section class="panel"><h2>When you spent</h2>${bars(Object.entries(halves))}<div class="foot">These are totals for the statement dates. The two parts of the month may include different numbers of days, so compare them with care.</div></section></div>`;
  }
  function modelLab() {
    const categories = ['Household total',...data.forecasts.filter(row=>row.category!=='Household total').map(row=>row.category)];
    return title('04','Forecast comparison','See how the methods compared with actual past spending.')+
      `<div class="controls"><label>Compare a category<select id="evaluation-category">${categories.map(cat=>`<option value="${escape(cat)}">${escape(categoryLabel(cat))}</option>`).join('')}</select></label></div><div id="model-scores"></div>`+
      `<section class="panel"><h2>Biggest differences from actual spending</h2><div id="error-rows"></div><div class="foot">A positive difference means the forecast was too high; a negative one means it was too low.</div></section>`+
      `<section class="panel section-gap"><h2>How we tested the forecasts</h2><p class="muted">Each method uses the same past 14-day periods. It learns only from information available before that period. Results from this limited history may not carry over to future spending.</p><details class="technical-details"><summary>Technical details</summary>${data.audit.map(row=>`<div class="audit-row"><span>${escape(row.origin)}</span><span>${escape(row.training_examples)} training rows</span><span>Last label: ${escape(row.last_training_target_end)}</span></div>`).join('')}<div class="foot">Test windows are 14 days apart. Training labels overlap and are correlated. ${data.meta.test_windows} test windows; interpret limited-history results cautiously.</div></details></section>`;
  }
  function updateScores() {
    const category = document.getElementById('evaluation-category').value;
    document.getElementById('model-scores').innerHTML=cards(models.map(model=>{const score=metric(model,category);return [model,money(score.MAE),'Average amount off (MAE) · '+modelNote(model)]}))+`<details class="technical-details score-details"><summary>Technical details: RMSE and bias</summary><p class="muted">RMSE gives extra weight to large misses. Bias shows whether predictions tend to be too high (positive) or too low (negative).</p>${models.map(model=>`<div class="mini-stat"><span>${escape(model)}</span><span>RMSE ${money(metric(model,category).RMSE)} · Bias ${money(metric(model,category).Bias)}</span></div>`).join('')}</details>`;
    const errors=data.errors.filter(row=>row.category===category).sort((a,b)=>Number(b.absolute_error)-Number(a.absolute_error)).slice(0,6);
    document.getElementById('error-rows').innerHTML=errors.map(row=>`<div class="row"><span class="date">${escape(row.origin.slice(0,10))}</span><span>${escape(row.model)}<small>Actual spending ${money(row.actual)} / predicted spending ${money(row.predicted)}</small></span><span>${money(row.error)}</span></div>`).join('');
  }
  function activity() {
    const kinds = [...new Set(data.transactions.map(row=>row.kind))];
    return title('05','Transactions','Find transactions by merchant, category or account.')+
      `<div class="controls"><label class="search">Search transactions<input id="activity-search" placeholder="Merchant, category or account" value="${escape(search)}"></label><label>Transaction type<select id="activity-kind"><option>All types</option>${kinds.map(item=>`<option value="${escape(item)}"${item===kind?' selected':''}>${escape(kindLabel(item))}</option>`).join('')}</select></label></div><section class="panel"><div id="transaction-count" class="muted" aria-live="polite"></div><div id="transaction-rows"></div><div class="controls"><button class="action" id="previous">Previous</button><span id="page-label" class="muted"></span><button class="action" id="next">Next</button></div></section>`;
  }
  function updateTransactions() {
    const query=search.toLowerCase();
    const matches=data.transactions.filter(row=>(kind==='All types'||row.kind===kind)&&[row.description,row.category,rowCategory(row),row.account,row.kind,kindLabel(row.kind)].some(value=>value.toLowerCase().includes(query))).sort((a,b)=>b.date.localeCompare(a.date));
    const pages=Math.max(1,Math.ceil(matches.length/12));page=Math.max(1,Math.min(page,pages));
    document.getElementById('transaction-count').textContent=`${matches.length} matching transactions · 12 per page`;
    const shown=matches.slice((page-1)*12,page*12);
    document.getElementById('transaction-rows').innerHTML=shown.length?shown.map(row=>`<div class="row"><span class="date">${escape(row.date)}</span><span>${escape(row.description)}<small>${escape(rowCategory(row))} / ${escape(kindLabel(row.kind))} / ${escape(row.account)}</small></span><span class="tabular">${money(row.amount)}</span></div>`).join(''):'<div class="empty">No matching transactions. Try another search.</div>';
    document.getElementById('page-label').textContent=`Page ${page} of ${pages}`;
    document.getElementById('previous').disabled=page===1;document.getElementById('next').disabled=page===pages;
  }
  function information(key) {
    const content = {
      details: ['Your data', coverageLabel() + ' · ' + data.meta.covered_days + ' days of statements', data.meta.transaction_count + ' transactions. These dates describe the statements used, not a live account. Forecasts cover the 14 days immediately after the last included statement date.'],
      quality: ['Statement checks', 'What has been checked and what needs your review', 'We check dates, amounts, transaction types and possible duplicates. Automatic checks cannot confirm what every purchase was for or whether every account is included. Review unclear categories before relying on the totals.'],
      methods: ['How forecasts work', 'Three ways to estimate spending', 'Recent average uses your recent spending. Linear regression uses spending and calendar patterns. Random forest combines predictions from multiple decision trees. Each method estimates 14 days of spending, including fees and before refunds. Categories add up to the full forecast. Income and planned refunds are kept separate.'],
      evaluation: ['Forecast testing', 'Comparing predictions with actual past spending', data.meta.test_windows + ' separate 14-day periods were tested. Average amount off (MAE) shows the average dollar difference, ignoring whether a prediction was too high or too low. See Forecast comparison for results and expandable technical details. Limited past results do not guarantee future accuracy. Sample-data results do not show how forecasts work for real households.'],
      assistance: ['How AI was used', 'AI helped build this application', 'AI helped write substantial parts of the application, forecasting code, tests and documentation. People still need to check categories, account coverage and the results. AI assistance does not independently verify your finances.']
    };
    let [heading, description, text] = content[key];
    if(data.meta.source==='real_statement_pipeline' && key==='quality') text += ' '+data.meta.reconciliation_passed+' of '+data.meta.reconciliation_checks+' statement amount checks passed. '+data.meta.classification_review_rows+' transactions still need a category or type check. American Express file completeness was confirmed by you; independent statement totals were not available for those files.';
    if(data.meta.source==='real_statement_pipeline' && key==='details') text += ' Included accounts: '+data.meta.scope+'. These are saved statements; forecast dates may be in the past.';
    return title('DATA', heading, description) + `<section class="panel"><p>${escape(text)}</p></section>`;
  }
  let budgetProjection={days:14,income:0,expense:0};
  function budgetView(next) {
    const m=data.meta, rows=data.budget_rows;
    document.getElementById('command-view').hidden=true;
    const detail=document.getElementById('detail-view');detail.hidden=false;
    const names={command:'Budget overview',spending:'Budget spending breakdown',forecast:'Budget-based spending forecast',models:'Forecast comparison',transactions:'Budget line explorer'};
    const intro=title('BUDGET',names[next]||'Your budget',m.budget_month+' · Planned amounts, not actual transactions');
    const summary=cards([['Planned income',money(m.income),'Monthly budget'],['Planned spending',money(m.gross_expenses),'Monthly budget'],['Unallocated income',money(m.remaining),'Income minus planned spending']]);
    const categoryTotals={};rows.filter(r=>r.kind==='expense').forEach(r=>categoryTotals[r.category]=(categoryTotals[r.category]||0)+r.amount);
    const historyNote='<p>For trained Recent average, Linear regression and Random forest forecasts, upload actual dated spending history with 113-730 covered days. A monthly plan alone cannot supply training or accuracy measurements.</p>';
    let content='';
    if(next==='forecast') {
      content='<section class="panel"><h2>Forecast from your budget</h2><p>Uses your uploaded monthly amounts divided by the number of days in the selected month. Assumes an even daily spending rate; it does not predict bill dates.</p><label>Forecast days<input id="budget-days" type="number" min="1" max="366" step="1" value="'+budgetProjection.days+'"></label><div id="budget-projection" aria-live="polite"></div></section>'+
      '<section class="panel"><h2>Adjust the forecast scenario</h2><label>Extra planned income ($)<input id="budget-extra-income" type="number" min="0" step="0.01" value="'+budgetProjection.income+'"></label><label>Extra planned spending ($)<input id="budget-extra-expense" type="number" min="0" step="0.01" value="'+budgetProjection.expense+'"></label><p id="budget-plan-result" aria-live="polite"></p><p>Adjustments apply once over the chosen forecast horizon and persist while you navigate this tab. They reset on reload or a new upload. This is a projection, not an available account balance.</p></section>';
    } else if(next==='models') {
      content='<section class="panel"><h2>Available forecasting methods</h2><p><b>Budget daily-rate projection:</b> available using the amounts in your PDF.</p>'+historyNote+'<p>No MAE, RMSE or model ranking is displayed because this PDF contains a plan, not actual outcomes.</p><a href="#forecast" id="open-budget-forecast">Open budget forecast</a></section>';
    } else if(next==='transactions') {
      content='<section class="panel"><h2>Search your budget lines</h2><p>These are monthly plan entries, not bank transactions.</p><label>Search budget lines<input id="budget-search" type="search"></label><label>Budget line type<select id="budget-line-kind"><option value="all">All lines</option><option value="income">Income</option><option value="expense">Expense</option></select></label><p id="budget-line-count"></p><div id="budget-lines"></div><button class="action" id="budget-previous">Previous</button><span id="budget-page"></span><button class="action" id="budget-next">Next</button></section>';
    } else {
      content=summary+'<section class="panel"><h2>Planned spending by category</h2>'+bars(Object.entries(categoryTotals))+'</section><section class="panel"><h2>Budget lines</h2>'+rows.map(r=>'<div class="row"><span>'+escape(r.label)+'<small>'+escape(r.kind)+' / '+escape(r.category)+'</small></span><span>'+money(r.amount)+'</span></div>').join('')+'</section><section class="panel"><h2>What you can do next</h2><p>Open Spending forecast for a projection based on these amounts. Use Transactions to search the plan entries. Review labels and amounts before relying on the plan.</p></section>';
    }
    detail.innerHTML=intro+content+'<section class="panel"><a href="import.html">Upload another PDF or clear results</a></section>';
    root.querySelectorAll('[data-view]').forEach(button=>{button.classList.toggle('active',button.dataset.view===next);button.setAttribute('aria-pressed',String(button.dataset.view===next));});
    if(next==='forecast') {
      const update=()=>{
        const d=document.getElementById('budget-days'),i=document.getElementById('budget-extra-income'),e=document.getElementById('budget-extra-expense');
        if(!d.checkValidity()||!i.checkValidity()||!e.checkValidity()||!d.value||!i.value||!e.value){document.getElementById('budget-projection').textContent='Enter 1-366 whole days and nonnegative amounts with at most two decimals.';document.getElementById('budget-plan-result').textContent='';return;}
        budgetProjection={days:Number(d.value),income:Number(i.value),expense:Number(e.value)};
        const spend=Math.round(m.gross_expenses*100*budgetProjection.days/m.covered_days)+Math.round(budgetProjection.expense*100);
        const income=Math.round(m.income*100*budgetProjection.days/m.covered_days)+Math.round(budgetProjection.income*100);
        document.getElementById('budget-projection').innerHTML=cards([['Projected spending',money(spend/100),budgetProjection.days+' days · budget-based'],['Projected income',money(income/100),'Even daily allocation'],['Projected remainder',money((income-spend)/100),'Income minus spending']])+bars(Object.entries(categoryTotals).map(([cat,value])=>[cat,value*budgetProjection.days/m.covered_days]));
        document.getElementById('budget-plan-result').textContent='Scenario remainder: '+money((income-spend)/100)+'. Extra spending: '+money(budgetProjection.expense)+'.';
      };
      ['budget-days','budget-extra-income','budget-extra-expense'].forEach(id=>document.getElementById(id).addEventListener('input',update));update();
    }
    if(next==='models')document.getElementById('open-budget-forecast').addEventListener('click',event=>{event.preventDefault();navigate('forecast');});
    if(next==='transactions'){
      let budgetPage=1;
      const render=()=>{const q=document.getElementById('budget-search').value.toLowerCase(),kind=document.getElementById('budget-line-kind').value;const selectedRows=rows.filter(row=>(kind==='all'||row.kind===kind)&&(row.label+' '+row.category).toLowerCase().includes(q));const pages=Math.max(1,Math.ceil(selectedRows.length/12));budgetPage=Math.min(budgetPage,pages);document.getElementById('budget-line-count').textContent=selectedRows.length+' matching budget lines';document.getElementById('budget-lines').innerHTML=selectedRows.slice((budgetPage-1)*12,budgetPage*12).map(row=>'<div class="row"><span>'+escape(row.label)+'<small>'+escape(row.kind)+' / '+escape(row.category)+'</small></span><span>'+money(row.amount)+'</span></div>').join('')||'No matching budget lines.';document.getElementById('budget-page').textContent='Page '+budgetPage+' of '+pages;document.getElementById('budget-previous').disabled=budgetPage===1;document.getElementById('budget-next').disabled=budgetPage===pages;};
      ['budget-search','budget-line-kind'].forEach(id=>document.getElementById(id).addEventListener('input',()=>{budgetPage=1;render();}));document.getElementById('budget-previous').addEventListener('click',()=>{budgetPage--;render();});document.getElementById('budget-next').addEventListener('click',()=>{budgetPage++;render();});render();
    }
    status.textContent='Your uploaded budget - temporary planned amounts in this tab.';
  }
  function navigate(next, updateHistory=true) {
    if (!importPage && data.meta.source==='budget_pdf') {view=next;budgetView(next);if(updateHistory)history.pushState(null,'','#'+next);return;}

    if (importPage) {
      view='import';
      document.getElementById('command-view').hidden=true;
      document.getElementById('detail-view').hidden=true;
      return;
    }
    if(updateHistory && location.hash.slice(1)!==next) history.pushState(null,'','#'+next);
    view=next;root.querySelectorAll('[data-view]').forEach(button=>{button.classList.toggle('active',button.dataset.view===view);button.setAttribute('aria-pressed',String(button.dataset.view===view))});
    document.getElementById('command-view').hidden=view!=='command';
    const detail=document.getElementById('detail-view');detail.hidden=view==='command';
    if(view==='command'){updateOverview();return;}
    detail.innerHTML=({forecast,spending,models:modelLab,transactions:activity})[view]?.() || information(view);
    if(view==='forecast'){document.getElementById('model-select').addEventListener('change',event=>{selected=event.target.value;document.getElementById('forecast-bars').innerHTML=forecastBars()});setupPlan()}
    if(view==='models'){document.getElementById('evaluation-category').addEventListener('change',updateScores);updateScores()}
    if(view==='transactions'){
      document.getElementById('activity-search').addEventListener('input',event=>{search=event.target.value;page=1;updateTransactions()});
      document.getElementById('activity-kind').addEventListener('change',event=>{kind=event.target.value;page=1;updateTransactions()});
      document.getElementById('previous').addEventListener('click',()=>{page--;updateTransactions()});
      document.getElementById('next').addEventListener('click',()=>{page++;updateTransactions()});updateTransactions();
    }
  }
  function refreshOverview() {
    if(data.meta.source==='budget_pdf') {root.querySelector('.top>.tag').textContent='YOUR BUDGET';return;}
    root.querySelector('.top>.tag').textContent = data.meta.synthetic ? 'SAMPLE DATA' : (data.meta.source==='real_statement_pipeline'?'YOUR STATEMENTS · REVIEW NEEDED':'YOUR TRANSACTIONS');
    const summary = root.querySelector('#command-view .summaries');
    summary.innerHTML = cards([
      ['Total spent',money(data.meta.gross_expenses),'Before refunds · includes fees'],
      ['Next 14 days',money(total(selected)),selected + ' forecast'],
      ['Periods tested',String(data.meta.test_windows),'Separate 14-day periods']
    ]).replace(/^<div class="summaries">|<\/div>$/g,'');
    // Preserve updateOverview's hooks after rebuilding the three cards.
    summary.querySelectorAll('.value')[1].setAttribute('data-total','');
    summary.querySelectorAll('.muted')[1].setAttribute('data-model-name','');
    const forecastPanel = root.querySelector('section[aria-label="Spending forecast"]');
    forecastPanel.querySelector('.muted').textContent = 'Forecast for ' + forecastLabel();
    const diagnostics = root.querySelector('#command-view .grid > section:nth-child(2)');
    diagnostics.innerHTML = '<div class="panel-head"><h2>Past forecast results</h2><span class="idx">MAE</span></div><div class="muted">Average amount off for each 14-day forecast</div>' +
      models.map(model=>'<div class="mini-stat"><span>'+escape(model)+'</span><strong>'+money(metric(model).MAE)+'</strong></div>').join('') +
      '<div class="foot">'+escape(datasetNotice())+'</div><details class="technical-details"><summary>Technical details</summary><div class="mini-stat"><span>Historical examples used</span><strong>'+data.meta.training_examples+'</strong></div><div class="muted">Overlapping labels are correlated; these are not independent samples.</div></details>';
    const recent = root.querySelector('#command-view .activity');
    recent.innerHTML = '<div class="panel-head"><h2>Recent activity</h2><span class="idx">'+(data.meta.synthetic?'SAMPLE TRANSACTIONS':'YOUR TRANSACTIONS')+'</span></div>' +
      [...data.transactions].sort((a,b)=>b.date.localeCompare(a.date)).slice(0,3).map(row=>'<div class="row"><span class="date">'+escape(row.date)+'</span><span>'+escape(row.description)+'<small>'+escape(rowCategory(row))+' / '+escape(kindLabel(row.kind))+' / '+escape(row.account)+'</small></span><span>'+money(row.amount)+'</span></div>').join('');
    root.querySelector('#command-view .bottom span:first-child').textContent = data.meta.synthetic ? 'FICTIONAL SAMPLE DATA / NO LIVE ACCOUNTS' : 'YOUR STATEMENTS / REVIEW STILL NEEDED';
    updateOverview();
  }
  const status = root.querySelector('#analysis-status');
  let analyzing = false;
  async function runAnalysis(payload, restore=false) {
    if (analyzing) return;
    analyzing = true;
    root.querySelectorAll('#run-demo,#analyze-csv,#restore-analysis,#analyze-pdf').forEach(button=>button.disabled=true);
    status.setAttribute('role','status'); status.textContent='Loading analysis…';
    root.querySelector('.analysis-workspace')?.setAttribute('aria-busy','true');
    const controller = new AbortController();
    const timeout = setTimeout(()=>controller.abort(),120000);
    try {
      const response = await fetch(apiBase+(restore?'/api/runs/latest':payload?.mode==='pdf'?'/api/pdf':'/api/analyze'), restore?{signal:controller.signal}:{
        method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:controller.signal
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'The analysis could not finish.');
      if(result.review_required){window.DocumentReview.show(root,result,p=>runAnalysis(p));status.textContent='Review extracted data below. Forecasting has not run yet.';return;}
      if (result.schema_version!==1 || !result.meta || !['transactions','metrics','errors','audit','forecasts'].every(key=>Array.isArray(result[key]))) throw new Error('Unsupported result format; expected schema version 1.');
      if (['pdf_upload','budget_pdf'].includes(result.meta.source)) sessionStorage.setItem('pdf-analysis',JSON.stringify(result));
      else sessionStorage.removeItem('pdf-analysis');
      root.querySelector('#document-review')?.remove();
      budgetProjection={days:14,income:0,expense:0}; data=result; planEntries=[]; page=1; search=''; kind='All types';
      refreshOverview(); navigate(view,false);
      if (root.querySelector('#csv-import')) root.querySelector('#csv-import').open=false;
      status.setAttribute('role','status');
      status.textContent=data.meta.source==='budget_pdf'?'Budget ready · '+data.budget_rows.length+' labeled amounts · '+data.meta.budget_month+' · Planned spending '+money(data.meta.gross_expenses):datasetLabel()+(restore?' · Loaded saved results · ':' · Results ready · ')+data.meta.transaction_count+' transactions · '+data.meta.covered_days+' days of statements · '+data.meta.test_windows+' periods tested.'+(data.meta.excluded_outside_coverage?' '+data.meta.excluded_outside_coverage+' rows excluded outside statement dates.':'');
    } catch(error) {
      status.setAttribute('role','alert');
      const message=error.name==='AbortError'?'Analysis timed out.':error instanceof TypeError?(apiBase?'The local service is not running. Start the local application, then retry.':'The demo service is unavailable. Please retry shortly.'):error.message;
      status.textContent=message+' Previous dataset remains displayed ('+datasetLabel()+').' ;
    } finally {
      clearTimeout(timeout); analyzing=false;
      root.querySelectorAll('#run-demo,#analyze-csv,#restore-analysis,#analyze-pdf').forEach(button=>button.disabled=false);
      root.querySelector('.analysis-workspace')?.setAttribute('aria-busy','false');
    }
  }
  root.querySelector('#pdf-form')?.addEventListener('submit',async event=>{
    event.preventDefault();
    const files=[...root.querySelector('#pdf-files').files];
    if (!files.length || files.length>12 || files.reduce((n,f)=>n+f.size,0)>4000000) {status.textContent='Choose 1-12 PDFs totaling no more than 4 MB.';return;}
    try {
      const encoded=await Promise.all(files.map(file=>new Promise((resolve,reject)=>{
        const reader=new FileReader();reader.onload=()=>resolve({data:String(reader.result).split(',')[1]});reader.onerror=()=>reject(Error('File could not be read.'));reader.readAsDataURL(file);
      })));
      await runAnalysis({mode:'pdf',files:encoded,budget_month:root.querySelector('#budget-month')?.value,confirmed:root.querySelector('#pdf-confirm').checked});
    } catch(error) {status.textContent=error.message;}
  });
  root.querySelector('#clear-pdf')?.addEventListener('click',()=>{sessionStorage.removeItem('pdf-analysis');location.href='import.html';});
  root.querySelector('#restore-analysis')?.addEventListener('click',()=>runAnalysis(null,true));
  root.querySelector('#run-demo')?.addEventListener('click',()=>runAnalysis({mode:'demo'}));
  root.querySelector('#analysis-form')?.addEventListener('submit',async event=>{
    event.preventDefault();
    const file=root.querySelector('#transaction-file').files[0];
    const pasted=root.querySelector('#csv-text').value.trim();
    if (!file && !pasted) {status.setAttribute('role','alert');status.textContent='Choose a transaction file or paste transactions in CSV format.';return;}
    if (file && pasted) {status.setAttribute('role','alert');status.textContent='Choose one source: clear the pasted CSV or deselect the file.';return;}
    if (file && file.size>1900000) {status.setAttribute('role','alert');status.textContent='CSV is too large. Choose a file smaller than 1.9 MB.';return;}
    runAnalysis({mode:'csv',csv:file?await file.text():pasted,start:root.querySelector('#coverage-start').value,end:root.querySelector('#coverage-end').value,reviewed:root.querySelector('#coverage-reviewed').checked,synthetic:root.querySelector('#import-synthetic').checked});
  });
  root.querySelectorAll('[data-view]').forEach(button=>button.addEventListener('click',()=>navigate(button.dataset.view)));
  root.querySelectorAll('[data-model]').forEach(button=>button.addEventListener('click',()=>{selected=keys[button.dataset.model];updateOverview()}));
  root.querySelectorAll('[data-info]').forEach(button=>button.addEventListener('click',()=>{if(importPage){location.href='index.html#'+button.dataset.info;return;}navigate(button.dataset.info);button.closest('details').open=false}));
  root.addEventListener('keydown',event=>{if(event.key==='Escape')root.querySelector('.data-menu').open=false});
  const screenFromHash = () => {
    const key=location.hash.slice(1);
    return ['forecast','spending','models','transactions','details','quality','methods','evaluation','assistance'].includes(key)?key:'command';
  };
  navigate(screenFromHash(),false);
  window.addEventListener('hashchange',()=>navigate(screenFromHash(),false));
  let uploaded=null;
  try { uploaded=JSON.parse(sessionStorage.getItem('pdf-analysis')); } catch {}
  if (['pdf_upload','budget_pdf'].includes(uploaded?.meta?.source)) {data=uploaded;refreshOverview();navigate(view,false);status.textContent=data.meta.source==='budget_pdf'?'Your uploaded budget - temporary planned amounts in this tab.':'Your uploaded statements - temporary results in this tab. Review categories.';}
  if (!importPage && !uploaded) {
    fetch(apiBase+'/api/runs/latest',{signal:AbortSignal.timeout(5000)})
      .then(response=>response.ok?response.json():null)
      .then(result=>{
        if (!result || result.schema_version!==1) return;
        budgetProjection={days:14,income:0,expense:0}; data=result; planEntries=[]; refreshOverview(); navigate(view,false);
        status.textContent=datasetLabel()+' · Saved results · '+data.meta.transaction_count+' transactions.';
      })
      .catch(()=>{status.textContent='Showing fictional sample data. Saved results could not be loaded; please retry.';});
  }
})();
