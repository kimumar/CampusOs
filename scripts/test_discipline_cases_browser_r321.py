"""Real Chromium executes the existing local route, not a server or full app."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]; static=root/'backend/accounts/static/accounts'
rows=json.loads((root/'scripts/fixtures/discipline_cases_r321.json').read_text())
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=browser.new_page();errors=[];requests=[]
    page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url))
    page.set_content('<input id="q"><input id="tier" type="checkbox"><button id="go">Analyse</button><pre id="result"></pre>')
    for name in ('study_material_r143.js','academic_numeric_r211.js','logical_route_m50a.js'):
        page.add_script_tag(content=(static/name).read_text())
    page.evaluate('''()=>{document.querySelector('#go').onclick=()=>{const q=document.querySelector('#q').value,steps=CWLogicalRouteM50A.resolve(q,null);if(!steps?.[0]?.discipline_case)throw Error('Wrong route');const r=CWAcademicNumericR211.disciplineCase(q,document.querySelector('#tier').checked);document.querySelector('#result').textContent=JSON.stringify(r);};}''')
    for item in rows:
        page.locator('#q').fill(item['q']);page.locator('#tier').uncheck();page.locator('#go').click();assert json.loads(page.locator('#result').inner_text())['status']=='restricted'
        page.locator('#tier').check();page.locator('#go').click();result=json.loads(page.locator('#result').inner_text());assert result['status']==item['status'],item
        if 'expected' in item:assert item['expected'] in result['message'],result
    assert not errors and not requests,(errors,requests)
    print(f'PASS Chromium {browser.version}: {len(rows)} route and case scenarios with restricted and eligible states, no network requests. Isolated DOM, not full application acceptance.')
    browser.close()
