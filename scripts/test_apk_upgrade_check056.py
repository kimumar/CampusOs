import unittest
from apk_upgrade_check056 import APP_ID, compare, parse, REVIEWED_LOCAL_PERMISSIONS


class ApkRules(unittest.TestCase):
    def setUp(self):
        self.badging = f"package: name='{APP_ID}' versionCode='17' versionName='1.0.0'\nuses-permission: name='android.permission.INTERNET'\n"
        self.signing = 'Signer #1 certificate SHA-256 digest: ' + 'a'*64 + '\n'
        self.reference = parse(self.badging, self.signing)
        self.candidate = self.reference | {'version_code': 18}

    def test_compatible(self):
        self.assertTrue(compare(self.reference, self.candidate, 'release')['compatible_under_checked_rules'])

    def test_identity_and_version(self):
        for patch in ({'application_id':'different.app'}, {'signer_sha256':'b'*64}, {'version_code':17}, {'version_code':16}):
            self.assertFalse(compare(self.reference, self.candidate | patch, 'release')['compatible_under_checked_rules'])

    def test_debug_and_permission_changes(self):
        self.assertFalse(compare(self.reference, self.candidate | {'debuggable':True}, 'release')['compatible_under_checked_rules'])
        self.assertFalse(compare(self.reference, self.candidate, 'debug')['compatible_under_checked_rules'])
        self.assertTrue(compare(self.reference, self.candidate | {'debuggable':True}, 'debug')['compatible_under_checked_rules'])
        self.assertFalse(compare(self.reference, self.candidate | {'permissions':['android.permission.CAMERA']}, 'release')['compatible_under_checked_rules'])

    def test_invalid_metadata(self):
        for data, signing in [(self.badging, ''), (self.badging, self.signing * 2), ('', self.signing), (self.badging.replace("versionCode='17'", "versionCode='0'"), self.signing)]:
            with self.assertRaises(ValueError): parse(data, signing)

    def test_parses_debug_and_sdk_permissions(self):
        result = parse(self.badging + "application-debuggable\nuses-permission-sdk-23: name='android.permission.CAMERA'\n", self.signing)
        self.assertTrue(result['debuggable'])
        self.assertIn('android.permission.CAMERA', result['permissions'])

    def test_reviewed_permissions_debug_only(self):
        ref = self.reference | {'debuggable': True}
        candidate = self.candidate | {'debuggable': True, 'permissions': ref['permissions'] + list(REVIEWED_LOCAL_PERMISSIONS)}
        self.assertFalse(compare(ref, candidate, 'debug')['compatible_under_checked_rules'])
        report = compare(ref, candidate, 'debug', True)
        self.assertTrue(report['compatible_under_checked_rules'])
        self.assertFalse(report['production_authorized'])
        self.assertEqual(set(report['reviewed_local_permissions']), set(REVIEWED_LOCAL_PERMISSIONS))
        self.assertFalse(compare(ref, candidate | {'permissions': candidate['permissions'] + ['android.permission.CAMERA']}, 'debug', True)['compatible_under_checked_rules'])
        self.assertFalse(compare(self.reference, candidate, 'debug', True)['compatible_under_checked_rules'])
        self.assertFalse(compare(self.reference, candidate | {'debuggable':False}, 'release', True)['compatible_under_checked_rules'])
        for patch in ({'application_id':'other.app'}, {'version_code':17}, {'signer_sha256':'b'*64}):
            self.assertFalse(compare(ref, candidate | patch, 'debug', True)['compatible_under_checked_rules'])

    def test_billing_permission_explicit_local_debug_only(self):
        permission = 'com.android.vending.BILLING'
        ref = self.reference | {'debuggable': True}
        candidate = self.candidate | {'debuggable': True, 'permissions': ref['permissions'] + [permission]}
        self.assertEqual(compare(ref, candidate, 'debug')['unreviewed_permissions'], [permission])
        approved = compare(ref, candidate, 'debug', True)
        self.assertTrue(approved['compatible_under_checked_rules'])
        self.assertEqual(approved['reviewed_local_permissions'], [permission])
        self.assertFalse(approved['production_authorized'])
        for mode, r, c in [('release', self.reference, candidate | {'debuggable': False}),
                           ('debug', self.reference, candidate),
                           ('debug', ref, candidate | {'signer_sha256': 'b'*64}),
                           ('debug', ref, candidate | {'version_code': 17})]:
            self.assertFalse(compare(r, c, mode, True)['compatible_under_checked_rules'])
        extra = candidate | {'permissions': candidate['permissions'] + ['android.permission.READ_CONTACTS']}
        self.assertEqual(compare(ref, extra, 'debug', True)['unreviewed_permissions'], ['android.permission.READ_CONTACTS'])
        self.assertFalse(compare(ref, extra, 'debug', True)['compatible_under_checked_rules'])

if __name__ == '__main__': unittest.main()
