"""Local-only real Chromium/Django integration. No provider or external mail."""
import os
import re
import shutil
from unittest import skipUnless
from unittest.mock import patch
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core import mail
from django.test import override_settings
from .models import StudentUser

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

@skipUnless(sync_playwright and shutil.which('chromium'), 'Local Chromium and Playwright required')
@override_settings(DEBUG=True, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False,
                   EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                   SECURE_SSL_REDIRECT=False, ALLOWED_HOSTS=['localhost','127.0.0.1','testserver'])
class BrowserIntegrationR352(StaticLiveServerTestCase):
    def test_registration_login_session_and_offline_shell(self):
        address='browser-r352@example.test'
        password='R352!synthetic-test-only'
        with patch.dict(os.environ, {'BREVO_API_KEY':''}), sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=shutil.which('chromium'),args=['--no-sandbox'])
            try:
                ctx=browser.new_context()
                ctx.route('**/*',lambda route:route.continue_() if route.request.url.startswith(self.live_server_url+'/') else route.abort())
                page=ctx.new_page()
                page.set_default_timeout(10000)
                self.assertEqual(page.goto(self.live_server_url+'/join/').status,200)
                page.locator('[name=email]').fill(address)
                page.locator('[name=password]').fill(password)
                for checkbox in page.locator('input[name^=legal_]').all():
                    checkbox.check()
                page.get_by_role('button',name='Create free account').click()
                self.assertIn('/join/verify/',page.url)
                self.assertEqual(len(mail.outbox),1)
                code=re.search(r'\b[0-9]{6}\b',mail.outbox[0].body).group()
                page.locator('[name=code]').fill(code)
                page.locator('form').first.locator('button').click()
                self.assertTrue(StudentUser.objects.get(email=address).email_verified)
                page.goto(self.live_server_url+'/app/sign-in/')
                page.locator('[name=email]').fill(address)
                page.locator('[name=password]').fill(password)
                page.get_by_role('button',name='Sign in',exact=True).click()
                self.assertTrue(page.url.endswith('/app/'),page.url)
                self.assertEqual(page.locator('[data-private-workspace]').count(),1)
                self.assertIn('no-store',page.reload().headers['cache-control'])
                self.assertTrue(page.url.endswith('/app/'))
                self.assertEqual(page.goto(self.live_server_url+'/app/profile/').status,200)
                # Activate the actual worker and prove that only public shell URLs are cached.
                page.evaluate("async () => {const r=await navigator.serviceWorker.register('/app/pwa-worker.js',{scope:'/app/'}); await navigator.serviceWorker.ready; return r.scope;}")
                page.reload()
                cached=page.evaluate("async () => {let all=[]; for(const k of await caches.keys()) for(const r of await (await caches.open(k)).keys()) all.push(new URL(r.url).pathname); return all;}")
                self.assertTrue(cached)
                self.assertTrue(all(p.startswith('/app/pwa/r248/') for p in cached),cached)
                ctx.set_offline(True)
                page.goto(self.live_server_url+'/app/')
                self.assertEqual(page.locator('[data-private-workspace]').count(),0)
                self.assertIn('Reconnect',page.locator('body').inner_text())
                ctx.set_offline(False)
                self.assertEqual(page.goto(self.live_server_url+'/app/').status,200)
                page.get_by_role('button',name='Sign out / switch account').click()
                page.goto(self.live_server_url+'/app/')
                self.assertIn('/app/sign-in/',page.url)
            finally:
                browser.close()

from django.test import TestCase, Client
from django.urls import reverse
from urllib.parse import urlsplit, parse_qs

@override_settings(DEBUG=True, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                   PASSWORD_RESET_PUBLIC_BASE_URL='https://testserver')
class DjangoJourneyR352(TestCase):
    def test_signup_recovery_session_and_pwa_routes(self):
        address='journey-r352@example.test'
        password='R352!synthetic-test-only'
        client=Client(enforce_csrf_checks=True)
        def post(url,data):
            return client.post(url,data,secure=True,HTTP_ORIGIN='https://testserver',
                               HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value)
        with patch.dict(os.environ, {'BREVO_API_KEY':''}):
            page=client.get('/join/',secure=True)
            docs={f"legal_{d['id']}":d['document_sha256'] for d in page.context['registration_documents']}
            response=post('/join/',{'email':address,'password':password,**docs})
            self.assertRedirects(response,'/join/verify/',fetch_redirect_response=False)
            code=re.search(r'\b[0-9]{6}\b',mail.outbox[-1].body).group()
            self.assertRedirects(post('/join/verify/',{'code':code}),'/join/login/',fetch_redirect_response=False)
            self.assertTrue(StudentUser.objects.get(email=address).email_verified)
            client.get('/app/sign-in/',secure=True)
            self.assertRedirects(post('/app/sign-in/',{'email':address,'password':password}),'/app/',fetch_redirect_response=False)
            for url in ('/app/','/app/profile/','/app/'):
                page=client.get(url,secure=True)
                self.assertEqual(page.status_code,200)
                self.assertIn('no-store',page['Cache-Control'])
                self.assertContains(page,'data-private-workspace')
            self.assertEqual(client.get('/app/gigs/',secure=True).status_code,403)
            self.assertNotEqual(client.get('/control/',secure=True).status_code,200)
            home=client.get('/app/',secure=True)
            self.assertEqual(post('/app/logout/',{'account_marker':home.context['form_marker']}).status_code,200)
            self.assertRedirects(client.get('/app/',secure=True),'/app/sign-in/',fetch_redirect_response=False)
            client.get('/join/forgot-password/',secure=True)
            self.assertEqual(post('/join/forgot-password/',{'email':address}).status_code,200)
            reset=urlsplit(mail.outbox[-1].body.split()[-1])
            self.assertEqual(reset.path,reverse('password_reset_page'))
            query={k:v[0] for k,v in parse_qs(reset.query).items()}
            self.assertEqual(client.get(reset.path,query,secure=True).status_code,200)
            new_password='R352!new-synthetic-password'
            self.assertEqual(post(reset.path,{**query,'password':new_password,'confirm':new_password}).status_code,200)
            self.assertTrue(StudentUser.objects.get(email=address).check_password(new_password))
            self.assertEqual(client.get('/app/manifest.webmanifest',secure=True).json()['scope'],'/app/')
            shell=client.get('/app/pwa/r248/offline.html',secure=True)
            self.assertContains(shell,'Reconnect')
            self.assertNotContains(shell,'data-private-workspace')
