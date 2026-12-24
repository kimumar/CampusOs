"""Isolated real Chromium test of the existing browser vault and review helper, not full runtime acceptance."""
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]; STATIC=ROOT/'backend/accounts/static/accounts'
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=b.new_page();errors=[];requests=[]
 page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url));page.set_content('<input id="q"><button id="run">Check</button><pre id="out"></pre>')
 for n in ('academic_knowledge_r299.js','chat_vault_r161.js'):page.add_script_tag(content=(STATIC/n).read_text())
 page.evaluate('''()=>{const v=CWChatVaultR161,k=CWAcademicKnowledgeR299,a='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',id='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',now=Date.UTC(2026,11,15),day=v.DAY;let state=v.newChat(v.empty(a),id,'Study',now);for(const [q,at,outcome] of [['practice concepts: force in physics',now-2*day,'review'],['practice concepts: dramatic irony',now-8*day,'first']]){const p=k.practice(q);state=v.append(state,id,{question:q,answer:'Prepared',intent:null,destination:null,premium:false,generated:false,minutes:null,created:at},now);state=v.saveStarter(state,id,v.chat(state,id).turns.length-1,q,p.items.map(()=>outcome));}window.paid=true;window.previous=null;document.querySelector('#run').onclick=()=>{const q=document.querySelector('#q').value,x=v.starterRevisionRequest(q,window.previous),out=document.querySelector('#out');if(!x?.valid){out.textContent='No supported review';return;}try{out.textContent=v.starterRevision(state,a,id,window.paid,now,x.minutes).text;window.previous={generated:false,premium:false,intent:null,destination:null,answer:v.STARTER_REVISION_PLACEHOLDER};}catch(_){out.textContent='Access unavailable';}};}''')
 def ask(q):page.locator('#q').fill(q);page.locator('#run').click();return page.locator('#out').inner_text()
 text=ask('plan my starter revision for 45 minutes');assert '45/45 minutes suggested' in text and 'force' in text.lower() and 'dramatic irony' in text.lower()
 assert '15/15 minutes suggested' in ask('make it 15 minutes')
 assert ask('review my starter practice and explain mass')=='No supported review'
 page.evaluate('window.paid=false');assert ask('review my starter practice')=='Access unavailable'
 assert not errors and not requests,(errors,requests)
 print(f'PASS Chromium {b.version}: bounded revision, contextual time change, mixed refusal, tier denial, zero network requests. Isolated module/DOM fixture.');b.close()
