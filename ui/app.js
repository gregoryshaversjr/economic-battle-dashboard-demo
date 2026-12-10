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
  const datasetNotice = () => data.meta.synthetic ? 'SYNTHETIC DATA — fictional transactions; no real household accuracy claim.' : 'USER-PROVIDED DATA — user-reviewed; not independently verified. No live account connection.';
  const models = ['Recent average', 'Linear regression', 'Random forest'];
  const keys = {baseline: models[0], linear: models[1], forest: models[2]};
  let selected = models[2], view = 'command', page = 1, search = '', kind = 'All types';
  const money = value => new Intl.NumberFormat('en-US', {style:'currency', currency:'USD'}).format(Number(value));
  const escape = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const total = model => Number(data.forecasts.find(row => row.category === 'Household total')[model]);
  const metric = (model, category = 'Household total') => data.metrics.find(row => row.model === model && row.category === category);
  const cards = items => `<div class="summaries">${items.map(([label,value,note])=>`<article class="stat"><div class="label">${escape(label)}</div><div class="value">${escape(value)}</div><div class="muted">${escape(note)}</div></article>`).join('')}</div>`;
  const title = (code, name, description) => `<header class="page-title"><div class="eyebrow">HOUSEHOLD INTELLIGENCE</div><h1>${escape(name)}</h1><div class="muted">${escape(description)}</div></header><div class="notice">${escape(datasetNotice())}</div>`;
  function bars(items) {
    const maximum = Math.max(1, ...items.map(item => Number(item[1])));
    return `<div class="bars">${items.map(([label,value])=>`<div class="bar"><div class="bar-label"><span>${escape(label)}</span><span>${money(value)}</span></div><div class="track"><div class="fill" style="width:${Math.max(0, Number(value)/maximum*100)}%"></div></div></div>`).join('')}</div>`;
  }
  const modelSelect = () => `<label>Forecast model<select id="model-select">${models.map(model=>`<option${model===selected?' selected':''}>${escape(model)}</option>`).join('')}</select></label>`;
  function forecastBars() {return bars(data.forecasts.filter(row=>row.category!=='Household total').map(row=>[row.category,Number(row[selected])]));}
  function updateOverview() {
    root.querySelectorAll('[data-total]').forEach(el => el.textContent = money(total(selected)));
    root.querySelector('[data-model-name]').textContent = selected + ' forecast';
    root.querySelectorAll('[data-model]').forEach(button => button.setAttribute('aria-pressed', String(keys[button.dataset.model] === selected)));
    root.querySelector('[data-bars]').innerHTML = forecastBars();
  }
  function forecast() {
    return title('02','Expense forecast',forecastLabel() + ' · 14-day category totals') +
      cards(models.map(model=>[model,money(total(model)),'Forecast gross purchases + fees'])) +
      `<section class="panel"><div class="panel-head"><h2>Forecast by category</h2><span class="idx">NEXT 14 DAYS</span></div><div class="controls">${modelSelect()}</div><div id="forecast-bars">${forecastBars()}</div></section>`+
      `<section class="panel section-gap"><h2>Income scenario</h2><div class="controls"><label>Expected 14-day income ($)<input id="income" type="number" min="0" step="50" value="0"></label></div><div id="scenario" aria-live="polite"></div><div class="foot">Income minus gross forecast expenses. Excludes debt, refunds and cash use; not an available-balance calculation.</div></section>`;
  }
  function scenario() {const input = document.getElementById('income');if(!input)return;const amount=Math.max(0,Number(input.value)||0);document.getElementById('scenario').innerHTML=cards(models.map(model=>[model,money(amount-total(model)),'Scenario remainder / shortfall']));}
  function spending() {
    const totals = {}, daily = {}, halves = {'Days 1–15':0,'Days 16–end':0};
    data.transactions.filter(row=>['purchase','fee'].includes(row.kind)).forEach(row=>{totals[row.category]=(totals[row.category]||0)+Number(row.amount);const part=Number(row.date.slice(-2))<=15?'Days 1–15':'Days 16–end';halves[part]+=Number(row.amount);daily[row.date]=(daily[row.date]||0)+Number(row.amount)});
    return title('03','Spending intelligence',coverageLabel() + ' · selected coverage')+
      cards([['Gross expenses',money(Object.values(totals).reduce((a,b)=>a+b,0)),'Purchases + fees'],['Covered days',String(data.meta.covered_days),'Includes zero-expense days'],['Transactions',String(data.transactions.length),'All transaction types']])+
      `<div class="grid"><section class="panel"><h2>Category breakdown</h2>${bars(Object.entries(totals).sort((a,b)=>b[1]-a[1]))}</section><section class="panel"><h2>Part-of-month spending</h2>${bars(Object.entries(halves))}<div class="foot">Descriptive totals only. Period lengths differ; these are not daily-average comparisons or established household patterns.</div></section></div>`;
  }
  function modelLab() {
    const categories = ['Household total',...data.forecasts.filter(row=>row.category!=='Household total').map(row=>row.category)];
    return title('04','Model lab','Same chronological evaluation windows. No future information in training.')+
      `<div class="controls"><label>Evaluation scope<select id="evaluation-category">${categories.map(cat=>`<option>${escape(cat)}</option>`).join('')}</select></label></div><div id="model-scores"></div>`+
      `<section class="panel"><h2>Largest forecast errors</h2><div id="error-rows"></div><div class="foot">Signed error = predicted − actual. Category and total errors can cancel.</div></section>`+
      `<section class="panel section-gap"><h2>Training boundary audit</h2>${data.audit.map(row=>`<div class="audit-row"><span>${escape(row.origin)}</span><span>${escape(row.training_examples)} training rows</span><span>Last label: ${escape(row.last_training_target_end)}</span></div>`).join('')}<div class="foot">Test windows are 14 days apart. Training labels overlap and are correlated. ${data.meta.test_windows} test windows; interpret limited-history results cautiously.</div></section>`;
  }
  function updateScores() {
    const category = document.getElementById('evaluation-category').value;
    document.getElementById('model-scores').innerHTML=cards(models.map(model=>{const score=metric(model,category);return [model,money(score.MAE),`MAE · RMSE ${money(score.RMSE)} · Bias ${money(score.Bias)}`]}));
    const errors=data.errors.filter(row=>row.category===category).sort((a,b)=>Number(b.absolute_error)-Number(a.absolute_error)).slice(0,6);
    document.getElementById('error-rows').innerHTML=errors.map(row=>`<div class="row"><span class="date">${escape(row.origin.slice(0,10))}</span><span>${escape(row.model)}<small>Actual ${money(row.actual)} / forecast ${money(row.predicted)}</small></span><span>${money(row.error)}</span></div>`).join('');
  }
  function activity() {
    const kinds = [...new Set(data.transactions.map(row=>row.kind))];
    return title('05','Transaction activity','Search and explore the selected dataset.')+
      `<div class="controls"><label class="search">Search activity<input id="activity-search" placeholder="Merchant, category or account" value="${escape(search)}"></label><label>Transaction type<select id="activity-kind"><option>All types</option>${kinds.map(item=>`<option${item===kind?' selected':''}>${escape(item)}</option>`).join('')}</select></label></div><section class="panel"><div id="transaction-count" class="muted" aria-live="polite"></div><div id="transaction-rows"></div><div class="controls"><button class="action" id="previous">Previous</button><span id="page-label" class="muted"></span><button class="action" id="next">Next</button></div></section>`;
  }
  function updateTransactions() {
    const query=search.toLowerCase();
    const matches=data.transactions.filter(row=>(kind==='All types'||row.kind===kind)&&[row.description,row.category,row.account,row.kind].some(value=>value.toLowerCase().includes(query))).sort((a,b)=>b.date.localeCompare(a.date));
    const pages=Math.max(1,Math.ceil(matches.length/12));page=Math.max(1,Math.min(page,pages));
    document.getElementById('transaction-count').textContent=`${matches.length} matching transactions · 12 per page`;
    const shown=matches.slice((page-1)*12,page*12);
    document.getElementById('transaction-rows').innerHTML=shown.length?shown.map(row=>`<div class="row"><span class="date">${escape(row.date)}</span><span>${escape(row.description)}<small>${escape(row.category)} / ${escape(row.kind)} / ${escape(row.account)}</small></span><span class="tabular">${money(row.amount)}</span></div>`).join(''):'<div class="empty">No matching transactions. Try another search.</div>';
    document.getElementById('page-label').textContent=`Page ${page} of ${pages}`;
    document.getElementById('previous').disabled=page===1;document.getElementById('next').disabled=page===pages;
  }
  function information(key) {
    const content = {
      details: ['Data details', coverageLabel() + ' · ' + data.meta.covered_days + ' covered days', data.meta.transaction_count + ' transactions. ' + data.meta.label + '. Python analyzes saved transactions; the forecast horizon is 14 days. No live bank accounts are connected.'],
      quality: ['Data quality', 'Validation and review status', 'The Python pipeline checks dates, finite amounts, transaction types, unresolved categories and possible duplicates. Actual bank statement reconciliation requires user verification; selected source: ' + data.meta.label + '.'],
      methods: ['Forecast methods', 'Three approaches on the same historical data', 'Recent-average baseline, linear regression and a small random forest predict category expenses for the next 14 days. Household totals sum category predictions. Features use only information available before each forecast.'],
      evaluation: ['Model evaluation', 'Chronological comparison and error analysis', data.meta.test_windows + ' nonoverlapping test windows compare MAE, RMSE and signed errors. Overlapping training labels are correlated. Synthetic performance does not establish real household accuracy. Full metrics and boundary audits are available in Model lab.'],
      assistance: ['AI assistance', 'Development and verification', 'AI helped generate the code, interface, tests and documentation. Contributions, corrections and checks are recorded in docs/ai_assistance_log.md. Student review and verification remain necessary.']
    };
    const [heading, description, text] = content[key];
    return title('DATA', heading, description) + `<section class="panel"><p>${escape(text)}</p></section>`;
  }
  function navigate(next, updateHistory=true) {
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
    if(view==='forecast'){document.getElementById('model-select').addEventListener('change',event=>{selected=event.target.value;document.getElementById('forecast-bars').innerHTML=forecastBars()});document.getElementById('income').addEventListener('input',scenario);scenario()}
    if(view==='models'){document.getElementById('evaluation-category').addEventListener('change',updateScores);updateScores()}
    if(view==='transactions'){
      document.getElementById('activity-search').addEventListener('input',event=>{search=event.target.value;page=1;updateTransactions()});
      document.getElementById('activity-kind').addEventListener('change',event=>{kind=event.target.value;page=1;updateTransactions()});
      document.getElementById('previous').addEventListener('click',()=>{page--;updateTransactions()});
      document.getElementById('next').addEventListener('click',()=>{page++;updateTransactions()});updateTransactions();
    }
  }
  function refreshOverview() {
    root.querySelector('.top>.tag').textContent = data.meta.synthetic ? 'SYNTHETIC DEMO' : 'USER DATA';
    const summary = root.querySelector('#command-view .summaries');
    summary.innerHTML = cards([
      ['Observed expenses',money(data.meta.gross_expenses),'Gross purchases + fees'],
      ['Next 14 days',money(total(selected)),selected + ' forecast'],
      ['Evaluation windows',String(data.meta.test_windows),'Chronological · nonoverlapping']
    ]).replace(/^<div class="summaries">|<\/div>$/g,'');
    // Preserve updateOverview's hooks after rebuilding the three cards.
    summary.querySelectorAll('.value')[1].setAttribute('data-total','');
    summary.querySelectorAll('.muted')[1].setAttribute('data-model-name','');
    const forecastPanel = root.querySelector('section[aria-label="Expense forecast"]');
    forecastPanel.querySelector('.muted').textContent = 'Forecast for ' + forecastLabel();
    const diagnostics = root.querySelector('#command-view .grid > section:nth-child(2)');
    diagnostics.innerHTML = '<div class="panel-head"><h2>Model diagnostics</h2><span class="idx">MAE</span></div><div class="muted">Dollars of error per 14-day household total</div>' +
      models.map(model=>'<div class="mini-stat"><span>'+escape(model)+'</span><strong>'+money(metric(model).MAE)+'</strong></div>').join('') +
      '<div class="foot">'+escape(datasetNotice())+'</div><div class="mini-stat"><span>Final training rows</span><strong>'+data.meta.training_examples+'</strong></div><div class="muted">Overlapping labels are correlated; these are not independent samples.</div>';
    const recent = root.querySelector('#command-view .activity');
    recent.innerHTML = '<div class="panel-head"><h2>Recent activity</h2><span class="idx">'+(data.meta.synthetic?'FICTIONAL TRANSACTIONS':'SELECTED TRANSACTIONS')+'</span></div>' +
      [...data.transactions].sort((a,b)=>b.date.localeCompare(a.date)).slice(0,3).map(row=>'<div class="row"><span class="date">'+escape(row.date)+'</span><span>'+escape(row.description)+'<small>'+escape(row.category)+' / '+escape(row.kind)+' / '+escape(row.account)+'</small></span><span>'+money(row.amount)+'</span></div>').join('');
    root.querySelector('#command-view .bottom span:first-child').textContent = data.meta.synthetic ? 'SYNTHETIC DATA / NOT A LIVE ACCOUNT' : 'USER DATA / NOT INDEPENDENTLY VERIFIED';
    updateOverview();
  }
  const status = root.querySelector('#analysis-status');
  let analyzing = false;
  async function runAnalysis(payload, restore=false) {
    if (analyzing) return;
    analyzing = true;
    root.querySelectorAll('#run-demo,#analyze-csv,#restore-analysis').forEach(button=>button.disabled=true);
    status.setAttribute('role','status'); status.textContent='Loading analysis…';
    root.querySelector('.analysis-workspace')?.setAttribute('aria-busy','true');
    const controller = new AbortController();
    const timeout = setTimeout(()=>controller.abort(),120000);
    try {
      const response = await fetch(apiBase+(restore?'/api/runs/latest':'/api/analyze'), restore?{signal:controller.signal}:{
        method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:controller.signal
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'The analysis could not finish.');
      if (result.schema_version!==1 || !result.meta || !['transactions','metrics','errors','audit','forecasts'].every(key=>Array.isArray(result[key]))) throw new Error('Unsupported result format; expected schema version 1.');
      data=result; page=1; search=''; kind='All types';
      refreshOverview(); navigate(view,false);
      if (root.querySelector('#csv-import')) root.querySelector('#csv-import').open=false;
      status.setAttribute('role','status');
      status.textContent=data.meta.label+(restore?' · Restored saved analysis · ':' · Python analysis · ')+data.meta.transaction_count+' transactions · '+data.meta.covered_days+' covered days · '+data.meta.test_windows+' evaluation windows.'+(data.meta.excluded_outside_coverage?' '+data.meta.excluded_outside_coverage+' rows excluded outside selected coverage.':'');
    } catch(error) {
      status.setAttribute('role','alert');
      const message=error.name==='AbortError'?'Analysis timed out.':error instanceof TypeError?(apiBase?'Cannot reach Python. Open start_backend.command (or run .venv/bin/python server.py), then retry.':'The demo service is unavailable. Please retry shortly.'):error.message;
      status.textContent=message+' Previous dataset remains displayed ('+data.meta.label+').';
    } finally {
      clearTimeout(timeout); analyzing=false;
      root.querySelectorAll('#run-demo,#analyze-csv,#restore-analysis').forEach(button=>button.disabled=false);
      root.querySelector('.analysis-workspace')?.setAttribute('aria-busy','false');
    }
  }
  root.querySelector('#restore-analysis')?.addEventListener('click',()=>runAnalysis(null,true));
  root.querySelector('#run-demo')?.addEventListener('click',()=>runAnalysis({mode:'demo'}));
  root.querySelector('#analysis-form')?.addEventListener('submit',async event=>{
    event.preventDefault();
    const file=root.querySelector('#transaction-file').files[0];
    const pasted=root.querySelector('#csv-text').value.trim();
    if (!file && !pasted) {status.setAttribute('role','alert');status.textContent='Choose a CSV file or paste normalized CSV.';return;}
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
  if (!importPage) {
    fetch(apiBase+'/api/runs/latest',{signal:AbortSignal.timeout(5000)})
      .then(response=>response.ok?response.json():null)
      .then(result=>{
        if (!result || result.schema_version!==1) return;
        data=result; refreshOverview(); navigate(view,false);
        status.textContent=data.meta.label+' · Loaded from saved analysis · '+data.meta.transaction_count+' transactions.';
      })
      .catch(()=>{status.textContent='Saved synthetic preview · Analysis service unavailable; please retry shortly.';});
  }
})();
