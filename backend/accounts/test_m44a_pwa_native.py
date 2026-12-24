"""Staged real Django PWA endpoint acceptance; no real student data required."""
from django.test import SimpleTestCase
from django.urls import reverse

class PublicPWARoutes(SimpleTestCase):
    def test_manifest_is_anonymous_and_scoped(self):
        r=self.client.get(reverse('cw_pwa_manifest_r248'),secure=True)
        self.assertEqual(r.status_code,200);self.assertEqual(r['Content-Type'],'application/manifest+json')
        self.assertEqual(r.json()['start_url'],'/app/');self.assertEqual(r.json()['scope'],'/app/');self.assertEqual(r.json()['display'],'standalone')
        self.assertNotIn('Set-Cookie',r.headers)
    def test_worker_and_assets_public_and_no_mutation(self):
        r=self.client.get(reverse('cw_pwa_worker_r248'),secure=True)
        self.assertEqual(r.status_code,200);self.assertEqual(r['Service-Worker-Allowed'],'/app/');self.assertEqual(r['X-CW-Public-Shell'],'r248')
        for name in ('offline.html','shell.css','icon-192.png','icon-512.png'):
            url=reverse('cw_pwa_asset_r248',kwargs={'name':name});r=self.client.get(url,secure=True);self.assertEqual(r.status_code,200);self.assertEqual(r['X-CW-Public-Shell'],'r248');self.assertEqual(self.client.post(url,secure=True).status_code,405)
        self.assertEqual(self.client.get(reverse('cw_pwa_asset_r248',kwargs={'name':'student-private.html'}),secure=True).status_code,404)
    def test_no_account_required_or_private_asset(self):
        r=self.client.get(reverse('cw_pwa_asset_r248',kwargs={'name':'offline.html'}),secure=True)
        self.assertContains(r,'Reconnect');self.assertNotContains(r,'csrfmiddlewaretoken');self.assertNotContains(r,'data-private-workspace')
        self.assertIn("default-src 'none'",r['Content-Security-Policy'])
