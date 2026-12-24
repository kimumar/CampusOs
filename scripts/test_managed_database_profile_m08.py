import tempfile
import unittest
from pathlib import Path
from managed_database_profile_m08 import verify, ProfileError

ROOT=Path(__file__).resolve().parents[1]

class ManagedDatabaseProfileTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve();(self.root/'backend').mkdir()
        self.db=self.root/'backend/local_dev.sqlite3';self.db.write_bytes(b'fixture')
        self.env={'DJANGO_DEBUG':'1','DJANGO_SETTINGS_MODULE':'config.settings'}
        self.profile={'root':str(self.root),'db':str(self.db),'env':self.env}
        self.url='sqlite:///'+self.db.as_posix()
    def test_r10_optional_database_url(self):
        r=verify(self.profile,self.root,{})
        self.assertEqual(r['database_url_mode'],'r10_local_default')
        self.assertFalse(r['effective_running_database_verified']);self.assertFalse(r['installation_authorized'])
        self.assertEqual(self.db.read_bytes(),b'fixture')
    def test_explicit_url(self):
        self.env['DATABASE_URL']=self.url
        self.assertEqual(verify(self.profile,self.root,{},True)['database_url_mode'],'explicit_local')
    def test_remote_or_conflicting_url(self):
        for url in ['postgresql://example.invalid/db','sqlite:///:memory:',self.url+'2','',None]:
            self.env['DATABASE_URL']=url
            with self.subTest(url=url),self.assertRaisesRegex(ProfileError,'DATABASE_URL conflicts'):
                verify(self.profile,self.root,{})
    def test_inherited_override(self):
        with self.assertRaisesRegex(ProfileError,'Installer environment DATABASE_URL conflicts'):
            verify(self.profile,self.root,{'DATABASE_URL':'postgresql://secret@host/db'})
    def test_wrong_db(self):
        self.profile['db']=str(self.root/'other.sqlite3')
        with self.assertRaisesRegex(ProfileError,'not the expected'):
            verify(self.profile,self.root,{})
    def test_missing_db(self):
        del self.profile['db']
        with self.assertRaisesRegex(ProfileError,'lacks project or database'):
            verify(self.profile,self.root,{})
    def test_wrong_settings_and_production_flags(self):
        for overrides in [{'DJANGO_SETTINGS_MODULE':'config.settings_production048'},{'CW_DB_HOST':'remote'},{'CAMPUS_WALK_PRODUCTION_SECURITY':'1'}]:
            with self.subTest(overrides=overrides),self.assertRaises(ProfileError):
                verify(self.profile,self.root,overrides)
    def test_live_binding_still_required(self):
        with self.assertRaisesRegex(ProfileError,'Live cutover needs explicit'):
            verify(self.profile,self.root,{},True)
    def test_no_implicit_create(self):
        self.db.unlink()
        with self.assertRaises(OSError):verify(self.profile,self.root,{})
        self.assertFalse(self.db.exists())
    def test_coordinator_checks_before_pause_and_backup(self):
        s=(ROOT/'scripts/Invoke-CampusWalk-ScopedValidation.ps1').read_text()
        self.assertNotIn('.env.DATABASE_URL',s)
        self.assertLess(s.index('Get-CWVerifiedLocalDatabase'),s.index('-Action Pause'))
        self.assertLess(s.rindex('Get-CWVerifiedLocalDatabase'),s.index('backup_sqlite056y.py'))
        u=(ROOT/'scripts/Install-CampusWalk-M08-Unified.ps1').read_text()
        self.assertIn('Get-CWEffectiveR10Proof',u);self.assertIn('r10_open_database_m08.py',u);self.assertLess(u.index('$authority permit'),u.index('-Action Pause'))
        self.assertIn('$LiveReleaseAuthorized=$false',u)
