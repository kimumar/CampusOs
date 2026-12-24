"""Chromium DOM fixtures using exact existing starter and route modules; not full app acceptance."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]; STATIC=ROOT/'backend/accounts/static/accounts'
rows=json.loads((ROOT/'scripts/fixtures/multidisciplinary_r336.json').read_text())
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=browser.new_page();errors=[];requests=[]
    page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url))
    page.set_content('<input id="q"><input id="mode"><button id="run">Check</button><pre id="out"></pre>')
    for name in ['study_material_r143.js','academic_numeric_r211.js','logical_route_m50a.js','academic_knowledge_r299.js']:
        page.add_script_tag(content=(STATIC/name).read_text())
    page.evaluate('''()=>{document.querySelector('#run').onclick=()=>{const q=document.querySelector('#q').value,r=document.querySelector('#mode').value==='route',k=CWAcademicKnowledgeR299;const out=!CWNotesR162.instructionSafe(q)?null:r?CWLogicalRouteM50A.resolve(q,null)?.[0]?.answer_mode:k.lookup(q)??k.composition(q)?.answer??null;document.querySelector('#out').textContent=JSON.stringify(out??null);};}''')
    for row in rows:
        page.locator('#q').fill(row['q']);page.locator('#mode').fill('route' if row.get('route') else 'knowledge');page.locator('#run').click();out=json.loads(page.locator('#out').inner_text());assert out is None if row['match'] is None else row['match'] in out,row
    assert not errors and not requests,(errors,requests)
    print(f'PASS Chromium {browser.version}: {len(rows)} multidisciplinary and grounded route fixtures; zero network requests. Not full application acceptance.');browser.close()
