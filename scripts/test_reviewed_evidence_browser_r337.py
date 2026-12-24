"""Chromium DOM fixtures for bounded public evidence display. No live provider or app runtime."""
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=b.new_page();errors=[];requests=[]
 page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url))
 page.set_content('<input id="q"><button id="run">Check</button><pre id="out"></pre>')
 page.add_script_tag(content=(ROOT/'backend/accounts/static/accounts/academic_knowledge_r301.js').read_text())
 page.evaluate('''()=>{const r={topic:'Federalism',discipline:'Politics',summary:'Synthetic political statement.',revision:'1',attribution:'Fixture A',source_url:'https://example.invalid/a',license:'CC-BY-4.0',provider:'wikipedia',reviewed_at:'2026-12-13',published_at:'2026-12-12',license_evidence_url:'https://example.invalid/license'};window.rows=[r,{...r,topic:'Dramatic irony',discipline:'Theatre Arts',summary:'Synthetic theatre statement.',attribution:'Fixture B'}];document.querySelector('#run').onclick=()=>document.querySelector('#out').textContent=CWReviewedKnowledgeR301.select(document.querySelector('#q').value,rows)??'No query';}''')
 def ask(q):
  page.locator('#q').fill(q);page.locator('#run').click();return page.locator('#out').inner_text()
 q='compare reviewed evidence for federalism in politics vs dramatic irony in theatre arts'
 s=ask(q);assert 'Fixture A' in s and 'Fixture B' in s and 'license evidence' in s
 page.evaluate('rows.pop()');s=ask(q);assert 'No currently reviewed material' in s and 'Fixture B' not in s
 page.evaluate("rows.push({...rows[0],summary:rows[0].summary.toUpperCase(),revision:'2'})");s=ask('reviewed evidence for federalism');assert 'disagree' in s and 'revision 2' in s and 'Synthetic political statement' not in s
 assert ask('reviewed evidence for my notes')=='No query'
 assert not errors and not requests,(errors,requests)
 print(f'PASS Chromium {b.version}: four reviewed-evidence DOM cases, zero network requests; not full app acceptance.');b.close()
