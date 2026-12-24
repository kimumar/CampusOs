import sys, struct, tempfile, unittest, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.zero_clearing_rules_r77 import verify
from accounts.campaign_finance_rules_r65 import project
from accounts.netted_rules_r73 import review_link
from accounts.campaign_settlement_rules_r67 import batch_lines
from release_android_m08 import validate_manifest,validate_defines
from play_bundle_r77 import elf64_aligned,check_bundle

class R77(unittest.TestCase):
    def test_zero_exact_non_bank(self):
        ref='cwc_'+'a'*32;receipt={'reference':ref,'gross_kobo':1000,'fee_kobo':10};s={'id':3,'gross':1000,'fee':10,'net':0,'deducted':990,'transactions':{ref:1000}}
        self.assertTrue(verify(s,[receipt],[review_link('refund',4,3,990)]))
        lines=[line for _,rows in project(1000,0,[('provider_allocate',1000,10),('provider_refund_allocate',990,990)]) for line in rows]
        self.assertEqual(sum(d-c for a,d,c in lines if a=='provider_clearing'),0)
        self.assertFalse(any(a=='bank' for a,d,c in lines))
        with self.assertRaises(ValueError):batch_lines(0,[('a',1000,10)],990)
        for bad in ([],[review_link('refund',4,3,989)],[review_link('refund',4,4,990)]):
            with self.assertRaises(ValueError):verify(s,[receipt],bad)
        with self.assertRaises(ValueError):verify({**s,'net':False},[receipt],[review_link('refund',4,3,990)])
    def test_manifest(self):
        xml='<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.example.campusos_mobile" android:versionCode="42"><uses-sdk android:targetSdkVersion="36"/><application android:allowBackup="false" android:usesCleartextTraffic="false"><meta-data android:name="com.google.android.play.billingclient.version" android:value="8.0.0"/></application></manifest>'
        self.assertTrue(validate_manifest(xml,42))
        for bad in (xml.replace('36','35'),xml.replace('8.0.0','7.1.1'),xml.replace('8.0.0','@string/billing_version'),xml.replace('com.google.android.play.billingclient.version','wrong')):
            with self.assertRaises(ValueError):validate_manifest(bad,42)
    def test_billing_define(self):
        values={'API_BASE_URL':'https://api.example.com','CW_TRUST_CLIENT':True,'CW_NATIVE_DEVICE_KEY':True,'CW_REQUEST_PROOF':True,'CW_ENTITLEMENT_KEY_ID':'test','CW_ENTITLEMENT_PUBLIC_KEY':'a'*43,'CW_GOOGLE_LIVE_BILLING':True}
        self.assertTrue(validate_defines(values))
        for change in ({'CW_GOOGLE_LICENSE_TEST':True},{'SUBSCRIPTION_EXTERNAL_CHECKOUT':True},{'CW_GOOGLE_LIVE_BILLING':'perhaps'}):
            with self.assertRaises(ValueError):validate_defines({**values,**change})
    def elf(self,align):
        d=bytearray(120);d[:7]=b'\x7fELF\x02\x01\x01';struct.pack_into('<H',d,18,183);struct.pack_into('<Q',d,32,64);struct.pack_into('<HH',d,54,56,1);struct.pack_into('<IIQQQQQQ',d,64,1,5,0,0,0,120,120,align);return bytes(d)
    def test_elf(self):
        self.assertTrue(elf64_aligned(self.elf(16384)))
        for bad in (self.elf(4096),self.elf(16383),b'bad'):
            with self.assertRaises(ValueError):elf64_aligned(bad)
    def test_bundle(self):
        with tempfile.TemporaryDirectory() as d:
            z=Path(d)/'a.aab'
            with zipfile.ZipFile(z,'w') as f:f.writestr('base/lib/arm64-v8a/libapp.so',self.elf(16384))
            self.assertEqual(check_bundle(z,'alignment: PAGE_ALIGNMENT_16K'),1)
            with self.assertRaises(ValueError):check_bundle(z,'alignment: PAGE_ALIGNMENT_4K')
            with zipfile.ZipFile(z,'w') as f:f.writestr('base/lib/arm64-v8a/libapp.so',self.elf(4096))
            with self.assertRaises(ValueError):check_bundle(z,'alignment: PAGE_ALIGNMENT_16K')
    def test_source_wiring(self):
        read=lambda name:(ROOT/name).read_text()
        self.assertIn('validate_zero(row)',read('backend/accounts/campaign_settlement_r67.py'))
        self.assertIn('settle_zero(a,',read('backend/accounts/campaign_views_r64.py'))
        self.assertIn('Reconciled — validated non-bank clearing',read('backend/accounts/settlement_exception_r73.py'))
        self.assertIn('maxOf(36, flutter.targetSdkVersion)',read('mobile/android/app/build.gradle.kts'))
        self.assertIn('play_bundle_r77.py',read('scripts/Build-CampusWalk-Play-M08.ps1'))
        self.assertIn('google_play_release_policy',read('backend/accounts/group_f_rules_r75.py'))
