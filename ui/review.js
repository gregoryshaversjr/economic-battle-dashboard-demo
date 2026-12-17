(() => {
 'use strict';
 const base=location.port==='5500'?'http://127.0.0.1:8765':'';
 const $=id=>document.getElementById(id), esc=x=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const selected=new Set();let data,busy=false;
 const cash=n=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(Number(n));
 function show(){
  if(!data)return;
  const query=$('review-search').value.toLowerCase();
  const rows=data.rows.filter(r=>($('review-filter').value==='all'||r.needs_review==='True')&&[r.description,r.account,r.category,r.kind].join(' ').toLowerCase().includes(query));
  $('review-count').textContent=rows.length+' matching transactions · largest amounts first';
  $('selection-count').textContent=selected.size+' selected';
  $('review-rows').innerHTML=rows.map(r=>`<label class="review-check"><input type="checkbox" data-source="${esc(r.source_id)}" ${selected.has(r.source_id)?'checked':''} ${busy?'disabled':''}><span>${esc(r.date)} · ${cash(r.amount)}<br><strong>${esc(r.description)}</strong><br>${esc(r.account)} · ${esc(r.kind)} · ${esc(r.category==='Other'?(['purchase','fee'].includes(r.kind)?'Spending — uncategorized':'Not categorized'):r.category)}<br><small>${esc(r.classification_rule)}</small></span></label>`).join('')||'<p>No transactions match.</p>';
  document.querySelectorAll('[data-source]').forEach(el=>el.addEventListener('change',()=>{el.checked?selected.add(el.dataset.source):selected.delete(el.dataset.source);$('selection-count').textContent=selected.size+' selected'}));
 }
 function load(result){data=result;$('review-category').innerHTML='<option value="">Choose a category</option>'+data.categories.map(c=>`<option value="${esc(c)}">${esc(c==='Other'?'Spending — uncategorized':c)}</option>`).join('');$('review-kind').innerHTML='<option value="">Keep each current type</option>'+data.types.map(t=>`<option value="${esc(t)}">${esc(t.replaceAll('_',' '))}</option>`).join('');show()}
 async function request(body){const response=await fetch(base+'/api/review',body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});const result=await response.json();if(!response.ok)throw Error(result.error||'Local review is unavailable.');return result}
 $('review-search').addEventListener('input',show);$('review-filter').addEventListener('change',show);
 $('review-form').addEventListener('submit',async event=>{event.preventDefault();if(busy)return;if(!selected.size){$('review-status').textContent='Select at least one transaction first.';return}
  busy=true;$('review-save').disabled=true;show();$('review-status').textContent='Saving your decisions and recalculating forecasts. Leave this page open…';
  try{const result=await request({edits:[...selected],category:$('review-new-category').value.trim()||$('review-category').value,kind:$('review-kind').value||null,confirmed:$('review-confirm').checked});selected.clear();$('review-new-category').value='';$('review-confirm').checked=false;load(result);$('review-status').textContent=result.saved+' transactions saved. Forecasts refreshed. Return to Overview to see updated results.'}
  catch(error){$('review-status').textContent='Changes could not be completed. '+error.message}
  finally{busy=false;$('review-save').disabled=false;if(data)show()}
 });
 request().then(result=>{load(result);$('review-status').textContent='Private local review. Original statement amounts and dates are preserved.';document.querySelector('.top>.tag').textContent='PRIVATE TRANSACTION REVIEW'}).catch(()=>{$('review-status').textContent='Review is available only in the local app with Python running on port 8765. Public demo editing is disabled.';$('review-save').disabled=true});
})();
