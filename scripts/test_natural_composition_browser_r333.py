"""Real Chromium execution of current modules; no app/server acceptance or network."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]; STATIC=ROOT/'backend/accounts/static/accounts'
rows=json.loads((ROOT/'scripts/fixtures/natural_composition_r333.json').read_text())
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=browser.new_page();errors=[];requests=[]
    page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url))
    page.set_content('<input id="q"><button id="run">Check</button><pre id="result"></pre>')
    for name in ['study_material_r143.js','academic_numeric_r211.js','logical_route_m50a.js']:
        page.add_script_tag(content=(STATIC/name).read_text())
    page.evaluate('''()=>{document.querySelector('#run').onclick=()=>{const q=document.querySelector('#q').value;const r=CWAcademicNumericR211.naturalDeduction(q);document.querySelector('#result').textContent=JSON.stringify({status:r?.status??null,answer:r?CWLogicalRouteM50A.resolve(q,null)?.[0]?.text:null,expected:r?.message??null});};}''')
    for item in rows:
        page.locator('#q').fill(item['q']);page.locator('#run').click();out=json.loads(page.locator('#result').inner_text());assert out['status']==item['status'] and out['answer']==out['expected'],item
    # Exercise the async source-witness race against the actual module in Chromium.
    rejected=page.evaluate('''async()=>{const v=CWNotesR162,scope='a'.repeat(64),note={id:'00000000-0000-4000-8000-000000000001',title:'Lecture',text:'Momentum is mass times velocity. Context.',updated:1,course_id:'c1',course_name:'Physics'},lib={version:1,scope,notes:[note]},opts={includeNotes:true,allowedCourses:new Set(['c1'])},hit=v.academicStatements(lib,scope,'Momentum','define',opts)[0];let release;const gate=new Promise(r=>release=r);const digest={subtle:{digest:async(...args)=>{await gate;return new Uint8Array(32).buffer;}}};const pending=v.documentWitness(lib,scope,hit,digest);note.text+=' Changed.';release();try{await pending;return false;}catch(e){return e.message==='Document changed.';}}''')
    assert rejected and not errors and not requests,(errors,requests)
    print(f'PASS Chromium {browser.version}: {len(rows)} natural deduction module/route cases and stale witness rejection; synthetic delayed digest in race test; zero network requests; not full app acceptance.');browser.close()
