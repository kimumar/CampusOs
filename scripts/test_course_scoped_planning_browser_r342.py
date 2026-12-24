"""Isolated real Chromium regression for protected scoped planning; no account/network."""
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
STATIC=ROOT/'backend/accounts/static/accounts'
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    page=browser.new_page(); requests=[]; errors=[]
    page.on('request',lambda r:requests.append(r.url));page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_content('<pre id="out"></pre>')
    for n in ('study_material_r143.js','academic_numeric_r211.js','logical_route_m50a.js','planning_r155.js','planning_r156.js'):
        page.add_script_tag(content=(STATIC/n).read_text())
    result=page.evaluate('''()=>{
      const r=CWLogicalRouteM50A,q='study tomorrow for 60 minutes from 08:00 to 12:00 for PHY 101';
      const prior={question:q,generated:false,premium:false,answer:'Do not trust this response.'};
      const a=r.resolve(q,null)[0],b=r.resolve('correct the course to ENG 101',prior)[0],c=r.resolve('make it 45 minutes',prior)[0];
      const d=r.scopedPlanRequest('study tomorrow for 999 minutes for PHY101');
      const e=r.courseScope({question:'show my courses for PHY 101'},{course:[]});
      document.querySelector('#out').textContent=JSON.stringify([a,b,c,d,e.valid]);
      return [a,b,c,d,e.valid];
    }''')
    a,b,c,d,e=result
    assert (a['course_code'],a['minutes'],a['day'])==('PHY 101',60,'tomorrow')
    assert (b['course_code'],b['minutes'])==('ENG 101',60)
    assert (c['course_code'],c['minutes'])==('PHY 101',45)
    assert d and not e and not errors and not requests,(result,errors,requests)
    print(f'PASS Chromium {browser.version}: course-scoped plan, correction, duration, malformed direct guard, missing course; zero network requests.');browser.close()
