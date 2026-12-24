"""Portable M44A source/route checks (Django runtime tests are staged separately)."""
import ast
from pathlib import Path
import unittest
import struct

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'backend/accounts'
STATIC = APP / 'static/accounts'

class PWA(unittest.TestCase):
    def test_public_asset_allowlist_and_bounded_sizes(self):
        tree=ast.parse((APP/'pwa_web_r248.py').read_text())
        entries=next(ast.literal_eval(x.value) for x in tree.body if isinstance(x,ast.Assign) and any(isinstance(y,ast.Name) and y.id=='FILES' for y in x.targets))
        self.assertEqual(set(entries),{'offline.html','shell.css','icon-192.png','icon-512.png'})
        for name,(filename,_) in entries.items():
            self.assertNotIn('/',filename)
            data=(STATIC/filename).read_bytes();self.assertLessEqual(len(data),512*1024)
            if name.startswith('icon-'):
                size=int(name[5:-4]);self.assertEqual(data[:8],b'\x89PNG\r\n\x1a\n');self.assertEqual(struct.unpack('>II',data[16:24]),(size,size))
    def test_routes_use_public_fixed_views_and_safe_methods(self):
        urls=(ROOT/'backend/config/urls.py').read_text()
        for route in ('app/manifest.webmanifest','app/pwa-worker.js','app/pwa/r248/<str:name>'):
            self.assertIn(route,urls)
        tree=ast.parse((APP/'pwa_web_r248.py').read_text()); funcs={x.name:x for x in tree.body if isinstance(x,ast.FunctionDef)}
        for name in ('manifest','worker','asset'):
            self.assertIn('require_safe',[ast.unparse(x) for x in funcs[name].decorator_list]);self.assertNotIn('request.',ast.unparse(funcs[name]))
        self.assertNotIn('render(',ast.unparse(tree));self.assertIn('FILES.get(name)',ast.unparse(funcs['asset']))
    def test_manifest_start_scope_and_existing_brand(self):
        src=(APP/'pwa_web_r248.py').read_text();self.assertIn('"start_url": "/app/"',src);self.assertIn('"scope": "/app/"',src);self.assertIn('"name": "Campus Walk"',src);self.assertIn('"display": "standalone"',src)
        for f in ('student_web_r133.html','campus_join.html','cw_landing034.html'):
            html=(APP/'templates/accounts'/f).read_text();self.assertIn('rel="manifest"',html);self.assertIn('cw_pwa_manifest_r248',html);self.assertIn('apple-touch-icon',html)
        self.assertIn('Service-Worker-Allowed',src);self.assertIn('X-CW-Public-Shell',src)
    def test_private_workspace_gates_unchanged(self):
        web=(APP/'student_web_r133.py').read_text();self.assertIn('add_never_cache_headers(response)',web);self.assertIn('request.user=current_student(request)',web);self.assertIn('_gigs_gate(request)',web)
        html=(STATIC/'pwa_offline_r248.html').read_text();self.assertNotIn('<script',html);self.assertNotIn('<form',html);self.assertNotIn('{{',html);self.assertIn('Reconnect',html)
        worker=(STATIC/'pwa_worker_r248.js').read_text();self.assertIn("request.method!=='GET'",worker);self.assertIn("credentials:'omit'",worker);self.assertEqual(worker.count('cache.put('),1);self.assertNotIn('indexedDB',worker);self.assertNotIn('localStorage',worker)
    def test_readonly_and_bounded_chat(self):
        js=(STATIC/'chat_ui_r161.js').read_text();self.assertIn('CHAT_PAGE=30,TURN_PAGE=40',js);self.assertIn('turnWindow(c.turns,turnPage)',js);self.assertIn('readOnly=!navigator.locks',js);self.assertIn('Automatic archiving deferred',js);self.assertIn('No unencrypted fallback',js);self.assertIn("cw_storage_unavailable",js);self.assertIn('v.CAREER_PLACEHOLDER',js)
        self.assertIn('navigator.onLine&&paid',js);self.assertIn("cache:'no-store'",js)
    def test_no_runtime_allowance_change(self):
        import json
        p=json.loads((ROOT/'handoff/intelligence-plan/APPROVED_EFFECTIVE_ALLOWANCE_R248.json').read_text())
        self.assertEqual(p['active_baseline'],dict(free_generation_daily=1,free_generation_monthly=3,free_logical_daily=30,plus_generation_daily=10,plus_generation_monthly=200,plus_logical_daily=150))
        self.assertEqual(p['approved_replacement_target'],dict(free_generation_daily=1,free_generation_monthly=3,free_logical_daily=30,plus_generation_daily=5,plus_generation_monthly=100,plus_logical_daily=500))
        self.assertFalse(p['activation_authorized'])
