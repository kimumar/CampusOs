"""Portable M18C tests: browser crypto and lifecycle, existing protocol, route integration."""
from pathlib import Path
import subprocess, shutil, unittest
ROOT=Path(__file__).resolve().parents[1]
def src(name):return (ROOT/name).read_text()
class M18C(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node unavailable')
    def test_browser_crypto_and_conflict(self):
        result=subprocess.run(['node',str(ROOT/'scripts/test_m18c_browser_r138.js')],check=True,capture_output=True,text=True,timeout=30)
        self.assertIn('assertions passed',result.stdout)
    def test_shared_service(self):
        view=src('backend/accounts/student_recovery_r138.py');service=src('backend/accounts/academic_sync_r98.py')
        self.assertIn('return metadata_sync_service(request)',service)
        self.assertIn('metadata_sync_service(SimpleNamespace(user=request.user, data=data))',view)
        for text in ('@student_route','@csrf_protect','constant_time_compare','_form_marker(request)','pending_required','MAX_BYTES','consent','metadata_version'):
            self.assertIn(text,view)
        self.assertIn('cw_student_recovery_sync_r138',src('backend/config/urls.py'))
    def test_no_automatic_upload_or_private_worker(self):
        s=src('backend/accounts/static/accounts/student_recovery_r138.js')
        for banned in ('setInterval(', 'serviceWorker.register','caches.open(', 'indexedDB.open(', 'innerHTML', 'eval('):self.assertNotIn(banned,s)
        self.assertEqual(s.count('localStorage.setItem('),1)
        self.assertIn('localStorage.setItem(storageKey,enc)',s)
        self.assertIn("credentials:'same-origin',cache:'no-store'",s)
        self.assertIn("await verify(data.records,n)",s)
        self.assertIn("await verify(imported.records,n)",s)
        self.assertIn("bind('push'",s)
        self.assertIn('expected_revision:r.revision',s)
    def test_invalidation_and_bounded_crypto(self):
        s=src('backend/accounts/static/accounts/student_recovery_r138.js');l=src('backend/accounts/static/accounts/student_web_r133.js')
        for text in ('600000','AES-GCM','PBKDF2','CampusWalkManualBackup/1','MAX_ROWS=400','MAX_PLAIN=1024*1024','cw-private-invalidated','epoch!==n','!panel.isConnected','localStorage.removeItem(storageKey)'):
            self.assertIn(text,s)
        self.assertIn('purgeRecovery(); refresh();',l)
        self.assertIn('cw-private-invalidated',l)
        self.assertIn('cw.recovery.r138.',l)
        self.assertIn('CampusWalkManualBackup/1',src('mobile/lib/services/manual_backup051.dart'))
