"""Real Chromium module execution: no server, no model, no full app acceptance."""
from pathlib import Path
import json
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]; static=root/'backend/accounts/static/accounts'
rows=json.loads((root/'scripts/fixtures/named_simulations_r320.json').read_text())
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=browser.new_page();errors=[];requests=[]
    page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url))
    page.set_content('<input id="q"><button id="build">Build</button><input type="range" id="i" min="0" max="80"><div id="diagram"></div><pre id="value"></pre>')
    for name in ('academic_numeric_r211.js','visual_preview_r182.js','academic_visual_m40a.js','study_material_r143.js','logical_route_m50a.js'):
        page.add_script_tag(content=(static/name).read_text())
    page.evaluate('''()=>{let r;const slider=document.querySelector('#i'),panel=document.querySelector('#diagram'),value=document.querySelector('#value');const show=()=>{panel.replaceChildren(CWVisualR182.render(CWAcademicVisualM40A.simulationDrawing(r,Number(slider.value)),document));value.textContent=CWAcademicVisualM40A.simulationValue(r,Number(slider.value));};document.querySelector('#build').onclick=()=>{r=CWAcademicVisualM40A.build(document.querySelector('#q').value,true);panel.replaceChildren();value.textContent=r.status;if(r.status==='ok'){slider.value='0';show();}};slider.onchange=()=>{if(r?.status==='ok')show();};}''')
    for item in rows:
        page.locator('#q').fill(item['q']);page.locator('#build').click()
        if item.get('status')=='unsupported':
            assert page.locator('#value').inner_text()=='unsupported';continue
        first=page.locator('#diagram svg circle').last.get_attribute('cx');page.locator('#i').evaluate('(el,i)=>{el.value=String(i);el.dispatchEvent(new Event("change"));}',item['index']);
        assert page.locator('#diagram svg circle').count()==1 and page.locator('#value').inner_text()
        last=page.locator('#diagram svg circle').last.get_attribute('cx');assert abs(float(last)-(86+504*item['index']/80))<1e-6
        if item['index']!=0:assert first!=last
    essay=page.evaluate('''async()=>{const n=CWNotesR162,s='d'.repeat(64),l={version:1,scope:s,notes:[{id:'00000000-0000-4000-8000-000000000001',title:'Local lecture',text:'Federalism is a system of divided authority.\\nFederalism counterarguments: Cost concerns are reported.',updated:1,course_id:'c',course_name:'Politics'}]},r=CWLogicalRouteM50A.resolve('write an essay on federalism from my notes for POL101',null);if(r[0].answer_mode!=='essay')return false;const rows=n.academicStatements(l,s,'Federalism','essay',{allowedCourses:new Set(['c']),includeNotes:true,course:'c'}),a=n.academicAnswer(rows,'Federalism','essay');return rows.length===2&&rows.some(x=>x.text.includes('Cost concerns'))&&a.includes('Coverage: 0/6')&&a.includes('A defensible conclusion is not established');}''')
    assert essay and not errors and not requests,(essay,errors,requests)
    print(f'PASS Chromium {browser.version}: {len(rows)} model/denial cases with actual slider DOM changes, one source essay route/extraction and unwitnessed-output rejection case, zero network requests; real SHA-256 tested in Node, not this insecure browser context; not full application acceptance.');browser.close()
