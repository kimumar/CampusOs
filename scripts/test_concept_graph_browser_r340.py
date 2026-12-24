"""Actual Chromium DOM fixture, no server or model. Does not certify the full application."""
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]; static=root/'backend/accounts/static/accounts'
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']); page=b.new_page(); errors=[]; requests=[]
    page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url))
    page.set_content('<input id="q"><button id="run">Render</button><div id="out"></div><pre id="text"></pre>')
    # Same script order as the application, including late knowledge module registration.
    for n in ('academic_numeric_r211.js','visual_preview_r182.js','academic_visual_m40a.js','academic_knowledge_r299.js','study_material_r143.js','logical_route_m50a.js'):
        page.add_script_tag(content=(static/n).read_text())
    page.evaluate('''()=>{window.paid=true;document.querySelector('#run').onclick=()=>{const q=document.querySelector('#q').value,out=document.querySelector('#out'),text=document.querySelector('#text'),r=CWAcademicVisualM40A.build(q,window.paid);out.replaceChildren();text.textContent=r.message+'\\n'+(r.summary||'');if(r.drawing)out.append(CWVisualR182.renderAccessible(r.drawing,document));};}''')
    def ask(q):
        page.locator('#q').fill(q);page.locator('#run').click();return page.locator('#text').inner_text()
    assert 'Not independently reviewed' in ask('show me a concept map of subtext')
    assert page.get_by_role('img').count()==1 and 'pragmatics' in page.locator('#out svg desc').text_content()
    assert 'acceleration' in ask('concept path: force to velocity') and 'force (physics) linked to acceleration (physics)' in page.locator('#out svg desc').text_content()
    assert 'Ambiguous topic' in ask('concept map: stress') and page.get_by_role('img').count()==0
    assert 'No recorded directed path' in ask('concept path: force to federalism') and page.get_by_role('img').count()==0
    page.evaluate('window.paid=false');assert 'Plus access' in ask('concept map: force') and page.get_by_role('img').count()==0
    assert not errors and not requests,(errors,requests)
    print(f'PASS Chromium {b.version}: late knowledge module, accessible typed graph, ambiguity, missing path, tier denial, zero network requests.');b.close()
