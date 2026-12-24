"""Authenticated identity is stable when recovering a device-bound rotation."""
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .test_m30b_r204_native import RotationRecoveryTests


class TrustedCredentialIdentityR351(RotationRecoveryTests):
    def test_authoritative_identity_survives_lost_response(self):
        key = Ed25519PrivateKey.generate()
        login = self.login(key)
        self.assertEqual(login.status_code,200)
        self.assertEqual(login.data['account_id'],str(self.user.pk))
        raw = login.data['refresh']
        first = self.rotate(key,raw,'a'*43)
        replay = self.rotate(key,raw,'a'*43)
        for response in (first,replay):
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.data['account_id'],str(self.user.pk))
        self.assertEqual(first.data['refresh'],replay.data['refresh'])
        self.assertIsNone(replay.data['offline_certificate'])
