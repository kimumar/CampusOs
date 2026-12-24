"""Real Chromium with synthetic authorized public bundle, no external network."""
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
static=root/'backend/accounts/static/accounts'
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    page=b.new_page();errors=[];urls=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:urls.append(r.url))
    page.set_content('<input id="question"><button id="ask">Ask</button><pre id="answer"></pre>')
    page.add_script_tag(content=(static/'academic_knowledge_r301.js').read_text())
    page.evaluate('''()=>{const api=CWReviewedKnowledgeR301;let previous=null,revoked=false;const row={id:'p',topic:'Federalism',discipline:'Politics',summary:'Synthetic political perspective.',revision:'1',attribution:'Fixture P',source_url:'https://example.invalid/p',license:'CC-BY-4.0',reviewed_at:'2026-12-01'};const econ={...row,id:'e',discipline:'Economics',summary:'Synthetic economic perspective.',attribution:'Fixture E',source_url:'https://example.invalid/e'};window.revoke=()=>revoked=true;const question=document.querySelector('#question'),answer=document.querySelector('#answer');document.querySelector('#ask').onclick=()=>{const q=question.value;const value=api.select(q,revoked?[row]:[row,econ],previous);answer.textContent=value??'No current reviewed answer';previous={question:q,answer:value,generated:false,premium:false};};}''')
    def ask(q,expect):
        page.locator('#question').fill(q);page.locator('#ask').click();page.wait_for_function('(s)=>document.querySelector("#answer").textContent.includes(s)',arg=expect);return page.locator('#answer').inner_text()
    assert 'Fixture P' in ask('Define federalism in politics','Fixture P')
    assert 'Fixture E' in ask('What about in economics?','Fixture E')
    text=ask('Compare federalism in politics vs economics','not a verified synthesis');assert 'Fixture P' in text and 'Fixture E' in text
    page.evaluate('revoke()');text=ask('Compare federalism in politics vs economics','No currently reviewed material');assert 'Fixture E' not in text
    assert not errors and not urls,(errors,urls)
    print('PASS Chromium '+b.version+': four rendered cases, synthetic reviewed rows, source removal reflected in selection, zero network requests; crypto/lease tested separately in Node; not complete application acceptance.')
    b.close()
