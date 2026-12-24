"""Real Chromium module fixture: no live account, no network, no native acceptance."""
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]; STATIC=ROOT/'backend/accounts/static/accounts'
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=b.new_page();errors=[];requests=[]
 page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url));page.set_content('<input id="q"><button id="run">Check</button><pre id="out"></pre>')
 for n in ('study_material_r143.js','academic_numeric_r211.js','logical_route_m50a.js'):page.add_script_tag(content=(STATIC/n).read_text())
 page.evaluate('''()=>{window.historyRows=[];document.querySelector('#run').onclick=()=>{const q=document.querySelector('#q').value,p=CWLogicalRouteM50A.resolve(q,historyRows.at(-1),historyRows.at(-2))?.[0];document.querySelector('#out').textContent=JSON.stringify(p);historyRows.push({question:q,generated:false,premium:false,answer:'Do not trust this answer.'});};}''')
 import json
 def ask(q):page.locator('#q').fill(q);page.locator('#run').click();return json.loads(page.locator('#out').inner_text())
 assert ask('study today for 60 minutes from 18:00 to 20:00')['day']=='today'
 p=ask('actually use tomorrow');assert (p['day'],p['minutes'],p['start'],p['end'])==('tomorrow',60,1080,1200)
 p=ask('correct the duration to 45 minutes');assert p['day']=='tomorrow' and p['minutes']==45
 assert ask('correct the study window to 08:00 to 09:00')['kind']=='reasoning' # anchor older than permitted
 ask('calculate 2*3');assert 'does not agree' in ask('correct the result to 5')['text']
 ask('compare force vs mass from my notes for PHY 101');p=ask('correct the course to ENG 101');assert p['course_code']=='ENG 101' and p['topics']==['force','mass']
 assert not errors and not requests,(errors,requests)
 print(f'PASS Chromium {b.version}: exact academic corrections, two-turn reconstruction, fail-closed anchor bound, independent arithmetic, protected course scope; zero network requests.');b.close()
