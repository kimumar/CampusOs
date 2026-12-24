"""Chromium source interaction fixture, real templates/scripts and mocked existing authorization responses; no live acceptance."""
import json,re,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]; T=ROOT/'backend/accounts/templates/accounts'; S=ROOT/'backend/accounts/static/accounts'
OWNER='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa'; SCOPE='a'*64; PASS='synthetic-long-passphrase'; STORE='cw.revision.r146.'+SCOPE; PLAN='cw.planner.r156.'+OWNER
courses=[dict(id='c1',code='PHY101',title='Physics',units=5),dict(id='c2',code='MTH101',title='Mathematics',units=2)]
info=dict(account=OWNER,epoch='e',witness='w',paid=True,cgpa_allowed=True,report_allowed=False,modes=['tomorrow','assistant'],course=[dict(id=c['id'],revision=1,payload={k:v for k,v in c.items() if k!='id'}) for c in courses],task=[],lecture=[])
policy=dict(account=OWNER,course_ids=['c1','c2'],unlimited=True,history_days=None); auth=dict(account=OWNER,epoch='e',scope=SCOPE,course_ids=['c1','c2'],history_days=None)
base=(T/'student_web_r133.html').read_text(); assert base.index('academic_numeric_r211.js')<base.index('revision_r146.js') and base.count('academic_numeric_r211.js')==1
rev=(T/'revision_r146.html').read_text(); rev=re.sub(r"{% if revision_section == 'recall' %}.*?{% endif %}",'',rev,flags=re.S); rev=re.sub(r'{% if not (?:revision_preview_allowed|forecast_allowed) %}disabled{% endif %}','',rev);rev=re.sub(r'{% if not revision_unlimited %}.*?{% endif %}','',rev,flags=re.S)
rev=re.sub(r'{% for c in revision_courses %}(.*?){% endfor %}',lambda m:''.join(re.sub(r'{{ c\.(\w+) }}',lambda n:str(c[n[1]]),m[1]) for c in courses),rev,flags=re.S)
for k,v in {'revision_owner':OWNER,'revision_scope':SCOPE,'revision_expiry':str(int(time.time())+3600),'revision_section':'mastery','revision_days|default_if_none:\'\'':'','revision_preview_limit':'40',"forecast_allowed|yesno:'true,false'":'true',"revision_unlimited|yesno:'true,false'":'true',"revision_preview_allowed|yesno:'true,false'":'true'}.items():rev=rev.replace('{{ '+k+' }}',v)
plan=(T/'planning_r156.html').read_text().replace("{% url 'cw_student_chat_r161' %}?status=recall",'/app/campus-ai/?status=recall').replace('{{ planning_mode }}','tomorrow').replace('{{ planning_minutes }}','60').replace("{{ planning|json_script:'cw-planning-context' }}",'<script type="application/json" id="cw-planning-context">'+json.dumps(info)+'</script>')
def page(body,files):return '<!doctype html><html><body><main data-private-workspace>'+re.sub(r'{%.*?%}|{{.*?}}','',body,flags=re.S)+'</main>'+''.join(f'<script src="/assets/{f}"></script>' for f in files)+'</body></html>'
common=['protected_study_r155.js','academic_numeric_r211.js','forecast_r150.js','revision_r146.js']; pages={'/revision/':page(rev,common),'/planner/':page(plan,common+['planning_r155.js','planning_r156.js','planning_ui_r156.js'])}
posts=[]; errors=[]; protected=False
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']); ctx=browser.new_context(); pg=ctx.new_page(); pg.on('pageerror',lambda e:errors.append(str(e)))
 def route(rt):
  from urllib.parse import urlsplit
  q=urlsplit(rt.request.url); path=q.path; query=q.query
  if path.startswith('/assets/'):
   rt.fulfill(status=200,content_type='application/javascript',body=(S/path.split('/')[-1]).read_text());return
  if rt.request.method=='POST':
   posts.append(rt.request.post_data); data={'token':'synthetic-token'}
  elif path=='/app/academic/assessment-access/': data={'protected':protected}
  elif query=='forecast_policy=1':data=policy
  elif query=='context=1':data=info
  elif query=='status=recall':data=auth
  elif path in pages:rt.fulfill(status=200,content_type='text/html',body=pages[path]);return
  else:rt.fulfill(status=404,body='not found');return
  rt.fulfill(status=200,content_type='application/json',body=json.dumps(data))
 pg.route('http://127.0.0.1:8765/**',route);pg.goto('http://127.0.0.1:8765/revision/'); l=pg.locator
 def unlock():
  l('#cw-r-password').fill(PASS);l('#cw-r-unlock').click();expect(l('#cw-r-status')).to_contain_text('Unlocked')
 unlock();l('summary',has_text='Private calculation practice').click();l('#cw-r-private-course').select_option('c1');l('#cw-r-private-topic').fill('Mechanics');l('#cw-r-private-question').fill('calculate x*2 where x=3');l('#cw-r-private-working').fill('2*x');l('#cw-r-private-chosen').select_option('1')
 for i,v in enumerate(['6','9','3','12']):l(f'#cw-r-private-option-{i}').fill(v)
 l('#cw-r-private-save').click();expect(l('#cw-r-status')).to_contain_text('Private scored practice saved');expect(l('#cw-r-private-output')).to_contain_text('Recorded expression evaluates to the verified result'); assert not posts
 raw=pg.evaluate('(k)=>localStorage.getItem(k)',STORE);assert 'Mechanics' not in raw and '2*x' not in raw
 l('#cw-r-lock').click();expect(l('#cw-r-status')).to_contain_text('locked');unlock();l('#cw-r-private-inspect').click();expect(l('#cw-r-private-output')).to_contain_text('Your recorded expression: 2*x');assert not posts
 policy['course_ids']=['c2'];l('#cw-r-private-inspect').click();expect(l('#cw-r-status')).to_contain_text('Access changed');expect(l('#cw-r-private-output')).to_be_empty();policy['course_ids']=['c1','c2']
 # Synthetic prior native records in the actual existing encrypted vault. This is a fixture, not measured learner outcome.
 seeded=pg.evaluate('''async ({owner,store,pass})=>{const r=CWRevisionR146,now=Date.now(),at=n=>new Date(now-n*86400000).toISOString(),prefix=owner+'::m02::',opened=await r.open(localStorage.getItem(store),pass,owner,crypto),v=opened.data,box=v.boxes.campus_academic_m02_v1;const attempt=(id,n,correct)=>({id,created_at:at(n),total:3,correct:correct?3:0,results:Array.from({length:3},(_,i)=>({question_id:'q'+i,course_id:'c1',topic:'Mechanics',question:'Question '+i,options:['a','b','c','d'],correct_index:0,chosen_index:correct?0:1,correct}))});box[prefix+'practice'].attempts.push(attempt('a',45,false),attempt('b',40,true),attempt('c',24,false),attempt('d',19,true));const sessions={};for(const [id,n] of [['s1',40],['s2',19]])sessions[owner+'::study_session::'+id]={id,finished_at:at(n),timed_minutes:25,course_id:'c1'};v.boxes.campus_study_sessions_v1=sessions;const trial=(id,n)=>({id,course_id:'c1',created_at:at(n),baseline_days:7,minutes:25,routine:'practice',status:'helpful',feedback_at:at(n-7),observation_complete:true});box[prefix+'brain_interventions_r90']={entries:[trial('t1',42),trial('t2',21)]};const raw=await r.seal(r.normalize(v,owner,now),opened.key,opened.salt,crypto);localStorage.setItem(store,raw);return raw;}''',dict(owner=OWNER,store=STORE,**{'pass':PASS}))
 pg.goto('http://127.0.0.1:8765/planner/');l('#cw-plan-password').fill(PASS);l('#cw-plan-unlock').click();expect(l('#cw-plan-status')).to_contain_text('Planner unlocked');l('summary',has_text='Optional local revision evidence').click()
 def preview():
  l('#cw-plan-revision-password').fill(PASS);l('#cw-plan-preview').click();expect(l('#cw-plan-review')).to_contain_text('Try Scored question practice');expect(l('#cw-plan-review')).to_contain_text('2 matched improving trials');expect(l('#cw-plan-confirm')).to_be_visible()
 preview();assert pg.evaluate('(k)=>localStorage.getItem(k)',PLAN) is None
 pg.evaluate('''async ({owner,store,pass})=>{const r=CWRevisionR146,o=await r.open(localStorage.getItem(store),pass,owner,crypto),v=r.discardTrial(o.data,'t1',Date.now(),null,new Set(['c1','c2']));localStorage.setItem(store,await r.seal(v,o.key,o.salt,crypto));}''',dict(owner=OWNER,store=STORE,**{'pass':PASS}));l('#cw-plan-confirm').click();expect(l('#cw-plan-status')).to_contain_text('Revision evidence changed');assert pg.evaluate('(k)=>localStorage.getItem(k)',PLAN) is None;assert len(posts)==1
 pg.evaluate('([k,v])=>localStorage.setItem(k,v)',[STORE,seeded]);preview();l('#cw-plan-confirm').click();expect(l('#cw-plan-status')).to_contain_text('Reviewed plan saved');expect(l('#cw-plan-saved')).to_contain_text('Try Scored question practice');assert len(posts)==3;assert all(PASS not in x and 'Mechanics' not in x and '2*x' not in x and 'Scored question practice' not in x for x in posts)
 protected=True;l('#cw-plan-preview').click();expect(l('[data-private-workspace]')).to_contain_text('held during protected competition');assert not errors,errors
 browser.close()
print('PASS Chromium fixture: private worked-step form, local score, encrypted reopen, fresh course scope, routine preview, changed evidence rejection, explicit save, no private payload, protected-study lock. Mocked existing same-origin authorization only; no Django/live acceptance.')
