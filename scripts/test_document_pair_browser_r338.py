"""Isolated real Chromium DOM execution, no live account/provider or full runtime acceptance."""
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]; STATIC=ROOT/'backend/accounts/static/accounts'
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=b.new_page();errors=[];requests=[]
 page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url));page.set_content('<input id="q"><button id="run">Check</button><pre id="out"></pre>')
 for n in ('study_material_r143.js','academic_numeric_r211.js','logical_route_m50a.js','academic_knowledge_r299.js'):page.add_script_tag(content=(STATIC/n).read_text())
 page.evaluate('''()=>{const route=CWLogicalRouteM50A,v=CWNotesR162,scope='a'.repeat(64),note={id:'00000000-0000-4000-8000-000000000001',title:'Lecture',text:'Federalism is distributed authority. Sovereignty means supreme authority. Federalism applications: Study shared powers. Sovereignty applications: Examine legitimacy.',updated:1,course_id:'c1',course_name:'Politics'},denied={...note,id:'00000000-0000-4000-8000-000000000002',course_id:'secret',text:'Federalism is private.'};window.lib={version:1,scope,notes:[note,denied]};window.prior=null;document.querySelector('#run').onclick=()=>{const q=document.querySelector('#q').value,p=route.resolve(q,window.prior)?.[0];if(!p?.topics){document.querySelector('#out').textContent='No pair';return;}const sets=p.topics.map(t=>v.academicStatements(lib,scope,t,p.answer_mode,{includeNotes:true,allowedCourses:new Set(['c1'])}).map(r=>({...r,passage_sha256:'a'.repeat(64),prepared_sha256:'b'.repeat(64)})));document.querySelector('#out').textContent=v.compareAcademicSources(p.topics,sets,p.answer_mode);window.prior={question:q,generated:false,premium:false};};}''')
 def ask(q):page.locator('#q').fill(q);page.locator('#run').click();return page.locator('#out').inner_text()
 s=ask('compare federalism vs sovereignty from my notes');assert 'distributed authority' in s and 'supreme authority' in s and 'private' not in s
 s=ask('compare their applications');assert 'Study shared powers' in s and 'Examine legitimacy' in s
 page.evaluate("lib.notes[0].text='Federalism is distributed authority.'");s=ask('compare federalism vs sovereignty from my notes');assert 'At least one topic lacks eligible evidence' in s
 assert ask('compare federalism vs federalism from my notes')=='No pair'
 assert not errors and not requests,(errors,requests)
 print(f'PASS Chromium {b.version}: four paired review and follow-up cases; synthetic digest labels in DOM fixture, zero network requests. Cryptographic witness checks exercised in Node.');b.close()
