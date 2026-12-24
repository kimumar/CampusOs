"""M50A live read composition with the existing core debit and authority."""
import unittest
from unittest.mock import patch
from cwic import chat_service_r161 as service
import test_m50a_r253 as inherited
from cwic.assistant_contract_r136 import Authority

class LiveTurn(inherited.LocalTurn):
    def test_enum_scope_is_bounded_before_debit(self):
        for value in ['jobs',['jobs','jobs'],['jobs','gigs','internships'],['other student'],[{}],None]:
            with self.assertRaises(ValueError):self.local({'action':'local_turn','live':value})
        self.reserve.assert_not_called()
    def test_preview_uses_one_debit_and_no_model(self):
        with patch.object(service,'_local_live_preview',return_value='Verified fixture') as preview:
            r=self.local({'action':'local_turn','live':['class announcements','internships']})
            self.assertEqual([x['target'] for x in r['live_previews']],['class announcements','internships'])
            self.assertEqual(preview.call_count,2)
        self.reserve.assert_called_once();self.g.run_paid.assert_not_called()
    def test_no_paid_access_no_catalogue_read(self):
        self.paid=False
        r=self.local({'action':'local_turn','live':['jobs']})
        self.assertFalse(r['live_previews'][0]['available']);self.read.assert_not_called();self.reserve.assert_called_once()
    def test_revoke_during_preview(self):
        def revoke(*args):self.auth=Authority('u','2',frozenset());return 'private fixture'
        with patch.object(service,'_local_live_preview',side_effect=revoke):
            with self.assertRaises(PermissionError):self.local({'action':'local_turn','live':['class group']})
        self.reserve.assert_called_once()
