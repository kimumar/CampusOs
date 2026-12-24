"""Actual Chromium execution of the existing browser modules; no backend or network navigation."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];S=ROOT/'backend/accounts/static/accounts'
rows=json.loads((ROOT/'scripts/fixtures/propositional_r317.json').read_text())
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=b.new_page();errors=[];requests=[]
    page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url))
    page.set_content('<html><body><input id="q"><button id="run">Check</button><pre id="result"></pre></body></html>')
    for name in ('study_material_r143.js','academic_numeric_r211.js','logical_route_m50a.js'):
        page.add_script_tag(content=(S/name).read_text())
    page.evaluate('''()=>{document.querySelector('#run').onclick=()=>{const q=document.querySelector('#q').value;const r=CWAcademicNumericR211.propositionalQuestion(q);const s=CWLogicalRouteM50A.resolve(q,null);document.querySelector('#result').textContent=JSON.stringify({r,s});};}''')
    for row in rows:
        page.locator('#q').fill(row['q']);page.locator('#run').click();d=json.loads(page.locator('#result').inner_text());r=d['r'];assert r['status']==row['status'],row
        if 'counts' in row:assert [r['assignments'],r['satisfying'],r['support']]==row['counts'],row
        if 'counterexample' in row:assert r['counterexample']==row['counterexample'],row
        assert d['s'][0]['kind']=='reasoning' and d['s'][0]['text']==r['message'],row
    assert not errors and not requests,(errors,requests);print('PASS Chromium version',b.version,':',len(rows),'actual module/DOM cases; zero network requests; isolated fixture, not full Campus AI or Django acceptance.');b.close()
