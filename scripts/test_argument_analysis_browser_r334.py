"""Isolated actual Chromium module and DOM tests; no production or network."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];STATIC=ROOT/'backend/accounts/static/accounts'
rows=json.loads((ROOT/'scripts/fixtures/argument_analysis_r334.json').read_text())
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=b.new_page();errors=[];requests=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url));page.set_content('<input id="q"><input id="f"><button id="run">Check</button><pre id="out"></pre>')
 for name in ['study_material_r143.js','academic_numeric_r211.js','logical_route_m50a.js']:page.add_script_tag(content=(STATIC/name).read_text())
 page.evaluate('''()=>{document.querySelector('#run').onclick=()=>{const q=document.querySelector('#q').value,f=document.querySelector('#f').value,n=CWAcademicNumericR211,route=CWLogicalRouteM50A,r=n.propositionalQuestion(q)??n.naturalDeduction(q),s=route.resolve(q,null),h=f?n.argumentScenario(q,f):null,t=f?route.resolve(f,{question:q,generated:false,premium:false,answer:'forged'}):null;document.querySelector('#out').textContent=JSON.stringify({r,s,h,t});};}''')
 for row in rows:
  page.locator('#q').fill(row['q']);page.locator('#f').fill(row.get('follow',''));page.locator('#run').click();out=json.loads(page.locator('#out').inner_text());r=out['r'];assert r['status']==row['status'] and out['s'][0]['text']==r['message'],row
  if row['status']!='unsupported':assert r['minimal_premises']==row['core'] and r['essential_premises']==row['essential'] and out['h']['hypothetical_status']==row['hypothetical'] and out['t'][0]['text']==out['h']['message'],row
 assert not errors and not requests,(errors,requests);print(f'PASS Chromium {b.version}: {len(rows)} argument and follow-up DOM fixtures, zero network requests. Not full app acceptance.');b.close()
