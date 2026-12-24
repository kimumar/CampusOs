"""Execute real Chromium module consumers without invoking production or network."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]; S=ROOT/'backend/accounts/static/accounts'
rows=json.loads((ROOT/'scripts/fixtures/categorical_r318.json').read_text())
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=b.new_page();errors=[];requests=[]
    page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url))
    page.set_content('<html><body><input id="q"><button id="run">Check</button><pre id="result"></pre></body></html>')
    for name in ('study_material_r143.js','academic_numeric_r211.js','logical_route_m50a.js'):
        page.add_script_tag(content=(S/name).read_text())
    page.evaluate('''()=>{document.querySelector('#run').onclick=()=>{const q=document.querySelector('#q').value;const r=CWAcademicNumericR211.categoricalQuestion(q);const s=CWLogicalRouteM50A.resolve(q,null);document.querySelector('#result').textContent=JSON.stringify({r,s});};}''')
    for row in rows:
        page.locator('#q').fill(row['q']);page.locator('#run').click();d=json.loads(page.locator('#result').inner_text());assert d['r']['status']==row['status'],row
        assert d['s'][0]['kind']=='reasoning' and d['s'][0]['text']==d['r']['message'],row
    # Actual DOM text rendering and local authorized selection; no real account or private records.
    data=page.evaluate('''()=>{const v=CWNotesR162,scope='a'.repeat(64),note={id:'00000000-0000-4000-8000-000000000001',title:'Lecture 2',text:'Momentum is mass times velocity.',updated:123,course_id:'c1',course_name:'Physics'},hidden={...note,id:'00000000-0000-4000-8000-000000000002',course_id:'c2',text:'Momentum is secret.'};const lib={version:1,scope,notes:[note,hidden]},opts={includeNotes:true,allowedCourses:new Set(['c1'])};const result=v.academicStatements(lib,scope,'Momentum','define',opts);document.querySelector('#result').textContent=JSON.stringify(result);return {rows:result,stale:v.documentHitCurrent({...lib,notes:[{...note,updated:124}]},scope,result[0]),unconsented:v.academicStatements(lib,scope,'Momentum','define').length};}''')
    assert len(data['rows'])==1 and data['rows'][0]['text']=='Momentum is mass times velocity.' and data['rows'][0]['source_kind']=='lecture_note'
    assert not data['stale'] and not data['unconsented'];assert 'secret' not in page.locator('#result').inner_text()
    assert not errors and not requests,(errors,requests);print(f'PASS Chromium {b.version}: {len(rows)} categorical route cases + 1 local grounding case; zero network requests; isolated module/DOM fixture, not application acceptance.');b.close()
