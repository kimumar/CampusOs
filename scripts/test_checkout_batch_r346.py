"""Actual checkout batch functions with synthetic stores; no network or ORM claim."""
import sys, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS, ModuleType
from unittest.mock import Mock, patch
from contextlib import nullcontext
from accounts.checkout_batch_rules_m51a import Candidate, bounded_candidates, execute_candidates
from accounts.opay_contract_m51a import OPayContractError
from accounts.payment_guard034 import OPAY_REFERENCE
from accounts.commerce_closure_rules_m01 import case_identity
from scripts.test_m30c_r205 import extract
from cwic.worker_outcomes_r115 import named_outcome

NOW=datetime(2026,12,15,12,tzinfo=timezone.utc)
ACCOUNT='12345678-1234-1234-1234-123456789abc'
REF='opay_'+'a'*32
OLD=NOW-timedelta(minutes=30)

class SharedBudget(unittest.TestCase):
    def test_oldest_first_with_one_shared_budget(self):
        p=Candidate('paystack',3,OLD-timedelta(minutes=1)); o=Candidate('opay_sandbox',2,OLD,REF,ACCOUNT); p2=Candidate('paystack',4,NOW)
        self.assertEqual(bounded_candidates([p2,o,p],2),[p,o])
        called=[]
        handlers={route:(lambda row,route=route:called.append((route,row.pk)) or ('sandbox_verified' if route=='opay_sandbox' else 'settled')) for route in ('paystack','opay_sandbox')}
        tick=Mock();r=execute_candidates([p2,o,p],2,handlers=handlers,checkpoint=tick)
        self.assertEqual(called,[('paystack',3),('opay_sandbox',2)]);self.assertEqual(tick.call_count,2)
        self.assertEqual(r,{'checked':2,'outcomes':{'settled':1,'sandbox_verified':1},'routes':{'paystack':1,'opay_sandbox':1}})
        self.assertEqual(named_outcome('provider_checkout_reconciliation',r),'success')
    def test_invalid_input_denied_before_calls(self):
        good=Candidate('paystack',1,OLD)
        for rows,limit in [([good,good],2),([Candidate('unknown',1,OLD)],1),([Candidate('paystack',True,OLD)],1),([Candidate('paystack',1,OLD.replace(tzinfo=None))],1),([good]*4,1),([good],True),([good],51)]:
            with self.subTest(rows=rows,limit=limit),self.assertRaises(ValueError):bounded_candidates(rows,limit)
        handler=Mock();tick=Mock()
        with self.assertRaises(ValueError):execute_candidates([good,Candidate('opay_live',1,OLD)],2,handlers={'paystack':handler},checkpoint=tick)
        handler.assert_not_called();tick.assert_not_called()
    def test_stop_propagates_and_never_dispatches_after_stop(self):
        h=Mock(return_value='settled');tick=Mock(side_effect=RuntimeError('stop'))
        with self.assertRaisesRegex(RuntimeError,'stop'):execute_candidates([Candidate('paystack',1,OLD)],1,handlers={'paystack':h},checkpoint=tick)
        h.assert_not_called()
    def test_owner_recovery_identity_domain(self):
        a=case_identity('opay','checkout_readback_unresolved','opay_sandbox:1',REF)
        self.assertEqual(a,case_identity('opay','checkout_readback_unresolved','opay_sandbox:1',REF))
        self.assertNotEqual(a,case_identity('opay','checkout_readback_unresolved','opay_live:1',REF))
        self.assertNotEqual(a,case_identity('paystack','checkout_readback_unresolved','opay_sandbox:1',REF))
        self.assertNotIn('opay_sandbox:1',str(a))

class Orchestration(unittest.TestCase):
    def setUp(self):
        self.settings=NS(CW_COMMERCE_SANDBOX_ACCOUNT=ACCOUNT,PAYSTACK_SECRET_KEY='synthetic')
        self.store=Mock();self.store.filter.return_value.exists.return_value=True
        self.sandbox=NS(sandbox_configured=Mock(return_value=True),reconcile=Mock(return_value='verified'))
        self.live=NS(scheduled_readback_allowed=Mock(return_value=False),reconcile=Mock(return_value='verified'))
        self.paystack=Mock(return_value='settled');self.case=Mock();self.tick=Mock()
        worker=ModuleType('accounts.worker_run056y');worker.checkpoint=self.tick
        self.modules=patch.dict(sys.modules,{'accounts.worker_run056y':worker});self.modules.start();self.addCleanup(self.modules.stop)
        self.row=Candidate('opay_sandbox',2,OLD,REF,ACCOUNT)
        self.env=extract({'_sandbox_account','_sandbox_ready','_opay_readback','reconcile_checkouts'},dict(__package__='accounts',settings=self.settings,CommerceReceiptM01=NS(objects=self.store),timezone=NS(now=lambda:NOW),sandbox=self.sandbox,live=self.live,OPAY_REFERENCE=OPAY_REFERENCE,OPayContractError=OPayContractError,ObjectDoesNotExist=LookupError,observe=self.case,INTERVAL=timedelta(minutes=5),execute_candidates=execute_candidates,reconcile_one=self.paystack),path='backend/accounts/checkout_batch_m51a.py')
        self.env['_paystack_due']=Mock(return_value=[Candidate('paystack',1,None)])
        self.env['_opay_due']=Mock(return_value=[self.row])
        self.run_batch=self.env['reconcile_checkouts'];self.readback=self.env['_opay_readback']
    def test_shared_batch_dispatches_to_actual_existing_route_contract(self):
        r=self.run_batch(limit=2,paystack=True,opay=True)
        self.assertEqual(r['outcomes'],{'settled':1,'sandbox_verified':1});self.paystack.assert_called_once_with(1)
        self.sandbox.reconcile.assert_called_once_with(REF,user_id=ACCOUNT,scheduled_receipt_id=2)
        self.live.reconcile.assert_not_called();self.case.assert_not_called();self.assertEqual(self.tick.call_count,2)
    def test_blocked_live_and_unconfigured_sandbox_do_not_read(self):
        self.sandbox.sandbox_configured.return_value=False
        r=self.run_batch(limit=2,paystack=True,opay=True)
        self.assertEqual(r['unavailable'],['opay']);self.assertEqual(r['checked'],1)
        self.assertEqual(named_outcome('provider_checkout_reconciliation',r),'partial')
        self.env['_opay_due'].assert_not_called();self.live.reconcile.assert_not_called();self.sandbox.reconcile.assert_not_called()
    def test_bad_sandbox_account_cannot_dispatch(self):
        self.settings.CW_COMMERCE_SANDBOX_ACCOUNT='invalid'
        self.assertEqual(self.run_batch(opay=True)['checked'],0);self.env['_opay_due'].assert_not_called()
    def test_live_path_requires_gate_at_dispatch(self):
        self.sandbox.sandbox_configured.return_value=False
        self.live.scheduled_readback_allowed.side_effect=[True,False]
        self.env['_opay_due'].return_value=[Candidate('opay_live',2,OLD,REF,ACCOUNT)]
        r=self.run_batch(opay=True);self.assertEqual(r['outcomes'],{'provider_unavailable':1});self.live.reconcile.assert_not_called()
    def test_live_hypothetical_authorized_adapter_only(self):
        self.sandbox.sandbox_configured.return_value=False;self.live.scheduled_readback_allowed.return_value=True
        self.env['_opay_due'].return_value=[Candidate('opay_live',2,OLD,REF,ACCOUNT)]
        self.assertEqual(self.run_batch(opay=True)['outcomes'],{'verified':1})
        self.live.reconcile.assert_called_once_with(REF,user_id=ACCOUNT,scheduled_receipt_id=2);self.sandbox.reconcile.assert_not_called()
    def test_uncertain_recovery_is_held_and_owner_review_case_created(self):
        self.sandbox.reconcile.side_effect=OPayContractError('raw-secret-fixture')
        self.assertEqual(self.readback(self.row,test=True),'readback_unresolved')
        self.store.filter.return_value.update.assert_called_once_with(checked_at=NOW)
        self.case.assert_called_once_with('opay','checkout_readback_unresolved','opay_sandbox:2',reference=REF)
        self.assertNotIn('raw-secret-fixture',str(self.case.call_args))
        self.assertEqual(named_outcome('provider_checkout_reconciliation',{'checked':1,'outcomes':{'readback_unresolved':1}}),'partial')
    def test_review_and_stale_are_not_success(self):
        self.sandbox.reconcile.return_value='review';self.assertEqual(self.readback(self.row,test=True),'review');self.case.assert_called_once()
        self.case.reset_mock();self.sandbox.reconcile.reset_mock();self.store.filter.return_value.exists.return_value=False
        self.assertEqual(self.readback(self.row,test=True),'superseded');self.sandbox.reconcile.assert_not_called();self.case.assert_not_called()
    def test_cross_provider_candidate_rejected(self):
        with self.assertRaises(ValueError):self.readback(self.row,test=False)
        self.store.filter.assert_not_called();self.live.reconcile.assert_not_called()
    def test_invalid_opt_in_never_dispatches(self):
        for options in ({},{'opay':1},{'paystack':True,'limit':True},{'opay':True,'limit':51}):
            with self.assertRaises(ValueError):self.run_batch(**options)
        self.tick.assert_not_called()

class AdapterGate(unittest.TestCase):
    def setUp(self):
        worker=ModuleType('accounts.worker_run056y');worker.checkpoint=Mock()
        self.checkpoint=worker.checkpoint
        modules=patch.dict(sys.modules,{'accounts.worker_run056y':worker});modules.start();self.addCleanup(modules.stop)
    def test_actual_hard_live_gate_prevents_credentials_and_release_probe(self):
        from accounts import opay_contract_m51a as contract
        cred=Mock();callback=Mock()
        fn=extract({'scheduled_readback_allowed'},dict(__package__='accounts',contract=contract,settings=NS(DEBUG=False,CW_OPAY_LIVE_ENABLED=True),credentials=cred,callback_url=callback),path='backend/accounts/opay_live_m51a.py')['scheduled_readback_allowed']
        self.assertFalse(fn());cred.assert_not_called();callback.assert_not_called()
    def test_sandbox_account_revocation_rechecked_before_commit(self):
        user=NS(is_superuser=False);row=NS(pk=2,user=user,state='pending',payment_id=None,checked_at=OLD)
        q=NS(reference=REF,account_id=ACCOUNT,amount_kobo=30000)
        allow=Mock(side_effect=[True,False]);service=ModuleType('accounts.commerce_m01');service.sandbox_allowed=allow;service.record_sandbox_outcome=Mock()
        client=NS(status=Mock(return_value=object()))
        env=extract({'reconcile'},dict(__package__='accounts',OPAY_REFERENCE=OPAY_REFERENCE,OPayContractError=OPayContractError,credentials=lambda:object(),transaction=NS(atomic=lambda:nullcontext()),_locked_reservation=Mock(return_value=row),_binding=Mock(return_value=q),_order=Mock(return_value='123'),timezone=NS(now=lambda:NOW),INTERVAL=timedelta(minutes=5),CommerceReceiptM01=NS(objects=Mock()),SandboxClient=lambda c:client,recovery_order=lambda *a:'123',sandbox_verdict=lambda *a:'verified',_claim_order=Mock()),path='backend/accounts/opay_checkout_m51a.py')
        with patch.dict(sys.modules,{'accounts.commerce_m01':service}):
            with self.assertRaisesRegex(OPayContractError,'account changed'):env['reconcile'](REF,user_id=ACCOUNT,scheduled_receipt_id=2)
        client.status.assert_called_once();self.checkpoint.assert_called_once();env['_claim_order'].assert_not_called();service.record_sandbox_outcome.assert_not_called()
    def test_live_gate_revocation_after_provider_read_blocks_commit(self):
        row=NS(pk=2,state='pending',payment=NS(checkout_checked_at=OLD,save=Mock()));q=NS(reference=REF,account_id=ACCOUNT,amount_kobo=30000);b={}
        gate=Mock(side_effect=[True,True,False]);client=NS(status=Mock(return_value=object()))
        env=extract({'reconcile'},dict(__package__='accounts',OPAY_REFERENCE=OPAY_REFERENCE,OPayContractError=OPayContractError,scheduled_readback_allowed=gate,credentials=lambda:object(),transaction=NS(atomic=lambda:nullcontext()),_locked=Mock(return_value=row),_bound=Mock(return_value=(q,b)),_order=Mock(return_value='123'),timezone=NS(now=lambda:NOW),INTERVAL=timedelta(minutes=5),LiveClient=lambda c:client,recovery_order=lambda *a:'123',sandbox_verdict=lambda *a:'verified',_claim=Mock(),record_event=Mock()),path='backend/accounts/opay_live_m51a.py')
        with self.assertRaisesRegex(OPayContractError,'authorization changed'):env['reconcile'](REF,user_id=ACCOUNT,scheduled_receipt_id=2)
        client.status.assert_called_once();self.checkpoint.assert_called_once();env['_claim'].assert_not_called();env['record_event'].assert_not_called()
    def test_wiring_and_default_disabled(self):
        root=Path(__file__).resolve().parents[1]
        worker=(root/'backend/cwic/autopilot052.py').read_text();command=(root/'backend/accounts/management/commands/reconcile_checkout_m01.py').read_text();view=(root/'backend/accounts/templates/accounts/commerce_owner_m01.html').read_text()
        self.assertIn("os.environ.get('CW_OPAY_CHECKOUT_RECONCILE','0')=='1'",worker);self.assertIn('reconcile_checkouts(limit=20,paystack=paystack_readback,opay=True)',worker)
        self.assertIn("if not options['apply']:",command);self.assertIn("choices=('paystack','opay','both')",command);self.assertIn('scheduled_readback_requested',view)

if __name__=='__main__':unittest.main()
