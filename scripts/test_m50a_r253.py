"""Portable checks for local-turn authority and shared core reservations."""
import sys, unittest, uuid
from types import ModuleType
from pathlib import Path
from unittest.mock import patch
from cwic import chat_service_r161 as service
from test_m24c_r161 import Turn
from cwic.assistant_contract_r136 import Authority

class LocalTurn(Turn):
    def local(self,data=None,authorize=lambda:True):
        capacity=ModuleType('cwic.capacity_m27b');capacity.current=lambda:(7,{});capacity.sampled_logical_metric=lambda *args:None
        with patch.dict(sys.modules,{'cwic.capacity_m27b':capacity}):
            return service.turn(self.u,data or {'action':'local_turn'},authorize,lambda:False,request_id=str(uuid.uuid4()))
    def test_one_debit_no_inference_or_records(self):
        r=self.local();self.assertEqual(r,{'local_authorized':True,'account':'u','epoch':'1','paid':True,'core_policy_revision':7,'usage':{'remaining':29}})
        self.reserve.assert_called_once();self.assertEqual(self.reserve.call_args.kwargs['payload'],{'action':'local_turn'});self.read.assert_not_called();self.g.run_paid.assert_not_called()
    def test_extra_data_rejected(self):
        with self.assertRaises(ValueError):self.local({'action':'local_turn','question':'private'})
        self.reserve.assert_not_called()
    def test_denied_before_debit(self):
        with self.assertRaises(PermissionError):self.local(authorize=lambda:False)
        self.reserve.assert_not_called()
    def test_revoked_after_debit_no_receipt(self):
        def revoke(*a,**k):self.auth=Authority('u','2',frozenset());return {'remaining':29}
        self.reserve.side_effect=revoke
        with self.assertRaises(PermissionError):self.local()
        self.reserve.assert_called_once();self.read.assert_not_called()
    def test_changed_paid_status(self):
        def downgrade(*a,**k):self.paid=False;return {'remaining':29}
        self.reserve.side_effect=downgrade
        with self.assertRaises(PermissionError):self.local()

class Wiring(unittest.TestCase):
    def test_prepaid_native_reuses_existing_locked_core_and_grant(self):
        root=Path(__file__).resolve().parents[1];s=(root/'backend/accounts/offline_allowance_r99.py').read_text().split('def reserve_ai_core',1)[1]
        for needle in ('StudentUser.objects.select_for_update()',"feature='ai_core'",'reserve_core_locked(u,','quota-tier:','session.expires_at','windows(timezone.now())','prior.reported_spent','quota-window:'):
            self.assertIn(needle,s)
        self.assertNotIn('AcademicUsageM24.objects.create',s)
    def test_clients_use_existing_debit_before_publication(self):
        root=Path(__file__).resolve().parents[1];dart=(root/'mobile/lib/screens/campus_ai_r161.dart').read_text().split('Future<bool> _tryLocalM50A',1)[1].split('Future<void> _send',1)[0];web=(root/'backend/accounts/static/accounts/chat_ui_r161.js').read_text().split('async function tryLocalM50A',1)[1].split('async function send',1)[0]
        # Check all current online authorization branches and native prepaid path before publication.
        self.assertLess(dart.index('spendCoreOffline'),dart.index('ChatHistoryR161.append'))
        self.assertLess(dart.index("turn:{'action':'local_turn',if(reviewed!=null)'knowledge_digest':reviewed.digest}"),dart.index('ChatHistoryR161.append'))
        self.assertLess(dart.index("turn:{'action':'local_turn','live':live}"),dart.index('ChatHistoryR161.append'))
        self.assertLess(dart.index("r['local_authorized']!=true"),dart.index('ChatHistoryR161.append'))
        for call in ("request({action:'local_turn'}", "request({action:'local_turn',live}", "request({action:'local_turn',knowledge_digest:reviewed.digest}"):
            self.assertLess(web.index(call),web.index('v.append'))
        self.assertLess(web.index('result.local_authorized!==true'),web.index('v.append'));self.assertIn('!navigator.onLine',web)
        # The exact transport payload remains free of private prompt, previous turn and document bytes.
        import re
        for source,pattern in ((dart,r"turn:\{('action':'local_turn'[^}]*?)\}"),(web,r"request\(\{(action:'local_turn'[^}]*?)\}")):
            matches=re.findall(pattern,source);self.assertTrue(matches)
            for payload in matches:self.assertNotRegex(payload,r'question|previous|excerpt|prompt')
