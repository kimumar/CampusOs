"""Portable real-browser DOM/WebCrypto test using the exact workspace fragment.
No Django, no external traffic. Browser routes are fulfilled in-process.
"""
import importlib.util, shutil, unittest, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
STATIC=ROOT/'backend/accounts/static/accounts'
@unittest.skipUnless(importlib.util.find_spec('playwright') and shutil.which('chromium'),'Chromium/Playwright unavailable')
class BrowserM20B(unittest.TestCase):
    def test_encrypted_local_lifecycle(self):
        import time
        from playwright.sync_api import sync_playwright
        template=(ROOT/'backend/accounts/templates/accounts/study_material_r143.html').read_text();fragment=template[template.index('<div id="cw-material"'):template.index('{% endif %}</section>')]
        import re
        fragment=re.sub(r'{% if peer_review %}.*?{% endif %}', '', fragment, flags=re.S)
        password='local-only passphrase';secret='My private lecture note must never reach server';scope='a'*64
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=shutil.which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);ctx=browser.new_context();page=ctx.new_page();requests=[]
            def route(r):
                path=r.request.url.split('localhost:8765',1)[-1];requests.append((path,r.request.method,r.request.post_data))
                if path in ('/study_material_r143.js','/student_web_r133.js'):
                    return r.fulfill(status=200,content_type='application/javascript',body=(STATIC/path[1:]).read_text())
                account='b'*64 if path=='/other' else scope
                body=fragment.replace('{{ material_scope }}',account).replace('{{ material_expiry }}',str(int(time.time())+3600)).replace('{{ material_section }}','notes')
                return r.fulfill(status=200,content_type='text/html',headers={'Content-Security-Policy':"default-src 'self'; script-src 'self'; object-src 'none'; form-action 'self'"},body='<html><head><script defer src="/student_web_r133.js"></script><script defer src="/study_material_r143.js"></script></head><body><main data-private-workspace>'+body+'</main></body></html>')
            page.route('**/*',route);page.goto('http://localhost:8765/notes');errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def unlock():
                page.locator('#cw-m-password').fill(password);page.locator('#cw-m-unlock').click();page.locator('#cw-m-content').wait_for(state='visible')
            def status(text):page.wait_for_function('(x)=>document.querySelector("#cw-m-status")?.textContent.includes(x)',arg=text)
            unlock();page.locator('#cw-m-title').fill('Thermodynamics');page.locator('#cw-m-text').fill(secret);page.locator('#cw-m-save').click();status('Saved locally')
            raw=page.evaluate('(key)=>localStorage.getItem(key)','cw.notes.r143.'+scope);self.assertNotIn(secret,raw);self.assertNotIn('Thermodynamics',raw)
            page.locator('#cw-m-lock').click();status('locked');self.assertEqual(page.locator('#cw-m-text').input_value(),'');unlock();page.locator('#cw-m-list').select_option(label='Thermodynamics');self.assertEqual(page.locator('#cw-m-text').input_value(),secret)
            page.locator('#cw-m-text').select_text();page.locator('#cw-m-consent').check();page.locator('#cw-m-select').click();page.wait_for_function('document.querySelector("#cw-m-selection").textContent.includes("No text sent")');page.locator('#cw-m-consent').uncheck();self.assertEqual(page.locator('#cw-m-selection').inner_text(),'')
            # Real file input, local preview and unsupported manual fallback.
            page.locator('#cw-m-file').set_input_files({'name':'unsupported.txt','mimeType':'text/plain','buffer':b'invalid'});page.locator('#cw-m-extract').click();status('Only readable PDF')
            stream=b'BT (Mechanics local extraction) Tj ET';pdf=b'%PDF-1.4\n1 0 obj\n<< /Type /Page /Contents 2 0 R >>\nendobj\n2 0 obj\n<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream\nendobj\n%%EOF'
            page.locator('#cw-m-file').set_input_files({'name':'local.pdf','mimeType':'application/pdf','buffer':pdf});page.locator('#cw-m-extract').click();status('Review the extracted');self.assertIn('Mechanics local extraction',page.locator('#cw-m-text').input_value());self.assertTrue(page.locator('#cw-m-pdf').is_visible())
            page.locator('#cw-m-save').click();status('Saved locally');page.locator('#cw-m-start').click();status('Local study session');self.assertIn('remaining',page.locator('#cw-m-timer').inner_text())
            ctx.set_offline(True);page.locator('#cw-m-title').fill('Offline note');page.locator('#cw-m-save').click();status('Saved locally');page.locator('#cw-m-lock').click();unlock();page.locator('#cw-m-list').select_option(label='Offline note');self.assertIn(secret,page.locator('#cw-m-text').input_value())
            ctx.set_offline(False);page.wait_for_load_state();page.goto('http://localhost:8765/other');unlock();self.assertEqual(page.locator('#cw-m-list option').count(),1);page.locator('#cw-m-password').fill(password);page.locator('#cw-m-backup').set_input_files({'name':'wrong.cwnotes','mimeType':'application/json','buffer':raw.encode()});page.locator('#cw-m-import').click();status('Browser storage, cryptography or file access unavailable');self.assertFalse(page.locator('#cw-m-restore').is_visible())
            page.goto('http://localhost:8765/notes');unlock();page.locator('#cw-m-list').select_option(label='Offline note');page.evaluate("window.dispatchEvent(new Event('cw-private-invalidated'))");status('Account or access changed');self.assertFalse(page.locator('#cw-m-content').is_visible());self.assertEqual(page.locator('#cw-m-text').input_value(),'');self.assertFalse(errors,errors)
            self.assertTrue(all(method=='GET' and data is None and secret not in path for path,method,data in requests));browser.close()
