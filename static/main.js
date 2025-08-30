async function postJSON(url, data){
  const res = await fetch(url, {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify(data)
  });
  if(!res.ok){
    const err = await res.json().catch(()=>({error: res.statusText}));
    throw new Error(err.error || 'Request failed');
  }
  return res.json();
}

function el(tag, attrs={}, children=[]){
  const node = document.createElement(tag);
  Object.entries(attrs).forEach(([k,v]) => {
    if(k === 'class') node.className = v;
    else if(k === 'html') node.innerHTML = v;
    else if(k.startsWith('on') && typeof v === 'function') node.addEventListener(k.substring(2), v);
    else node.setAttribute(k, v);
  });
  (Array.isArray(children)?children:[children]).forEach(c => {
    if(c===null || c===undefined) return;
    if(typeof c === 'string') node.appendChild(document.createTextNode(c));
    else node.appendChild(c);
  });
  return node;
}

async function exportReport(payload){
  const res = await fetch('/api/export', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({
      subject: payload.subject,
      start_date: payload.start_date,
      end_date: payload.end_date
    })
  });
  if(!res.ok){
    const err = await res.text();
    throw new Error(err || 'Export failed');
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `media_report_${payload.subject.replace(/\W+/g,'_')}_${payload.start_date}_to_${payload.end_date}.md`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function renderResults(payload){
  const root = document.getElementById('results');
  root.innerHTML = '';

  // Export button
  root.appendChild(el('div',{class:'card'},[
    el('button',{id:'exportBtn', onclick:()=>exportReport(payload)},'Export to Markdown')
  ]));

  const {subject, start_date, end_date, groups} = payload;
  if(!groups || groups.length===0){
    root.appendChild(el('div',{class:'empty'},`No results for "${subject}" between ${start_date} and ${end_date}.`));
    return;
  }
  groups.forEach(group => {
    const section = el('section',{class:'group'},[
      el('h2',{}, new Date(group.date).toLocaleDateString())
    ]);
    group.articles.forEach(a => {
      const article = el('article',{class:'article'},[
        el('h3',{}, a.title || 'Untitled'),
        el('div',{class:'meta'},[
          el('span',{class:'badge'},['Outlet: ', el('a',{href:a.link,target:'_blank',rel:'noopener'}, a.outlet)]),
          el('span',{class:'badge'},['By: ', a.author || '—'])
        ]),
        el('p',{class:'summary'}, a.summary || '—'),
      ]);
      if(a.quotes && a.quotes.length){
        const list = el('ul',{class:'quotes'}, a.quotes.map(q => el('li',{}, `“${q}”`)));
        article.appendChild(el('div',{},[el('strong',{},'Quotes mentioning subject:'), list]));
      }
      section.appendChild(article);
    });
    root.appendChild(section);
  });
}

document.getElementById('searchForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const subject = document.getElementById('subject').value.trim();
  const start = document.getElementById('start').value;
  const end = document.getElementById('end').value;
  const btn = document.getElementById('go');
  btn.disabled = true; const old = btn.textContent; btn.textContent = 'Searching…';
  const resultsRoot = document.getElementById('results');
  resultsRoot.innerHTML = '';
  try{
    const data = await postJSON('/api/search', {subject, start_date:start, end_date:end});
    renderResults(data);
  }catch(err){
    resultsRoot.appendChild(el('div',{class:'err'}, err.message));
  }finally{
    btn.disabled = false; btn.textContent = old;
  }
});

(function presetDates(){
  const today = new Date();
  const end = today.toISOString().slice(0,10);
  const start = new Date(today.getTime() - 6*24*3600*1000).toISOString().slice(0,10);
  document.getElementById('end').value = end;
  document.getElementById('start').value = start;
})();
