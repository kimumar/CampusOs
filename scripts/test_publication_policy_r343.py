"""Actual local-turn service and final delivery boundary, synthetic authorization."""
import sys,unittest,uuid
from scripts.test_m24c_r161 import Turn
from cwic import chat_service_r161 as service

class PolicyPublication(Turn):
    def test_policy_revoked_after_local_turn(self):
        revision=[7]
        sys.modules['cwic.capacity_m27b'].current=lambda:(revision[0],{})
        publish=service.delivery_authorizer(self.u,lambda:True)
        result=service.local_turn(self.u,{'action':'local_turn'},lambda:True,str(uuid.uuid4()),publish)
        self.assertTrue(service.result_delivery_authorized(result,publish,lambda _:False))
        revision[0]=8
        self.assertFalse(service.result_delivery_authorized(result,publish,lambda _:False))
        self.reserve.assert_called_once();self.g.run_paid.assert_not_called()
    def test_policy_witness_does_not_reduce_live_scope(self):
        publish=service.delivery_authorizer(self.u,lambda:True)
        publish.bind_local_policy(7)
        publish.bind(lambda _:True);publish.bind(lambda _:True)
        self.assertTrue(publish())
        with self.assertRaises(PermissionError):publish.bind(lambda _:True)
        with self.assertRaises(PermissionError):publish.bind_local_policy(7)
    def test_invalid_policy_revision_rejected(self):
        for revision in (-1,True,'7',None):
            publish=service.delivery_authorizer(self.u,lambda:True)
            with self.assertRaises(PermissionError):publish.bind_local_policy(revision)
    def test_revocation_during_telemetry(self):
        revision=[7];cap=sys.modules['cwic.capacity_m27b'];cap.current=lambda:(revision[0],{})
        cap.sampled_logical_metric.side_effect=lambda *a:revision.__setitem__(0,8)
        publish=service.delivery_authorizer(self.u,lambda:True)
        result=service.local_turn(self.u,{'action':'local_turn'},lambda:True,str(uuid.uuid4()),publish)
        self.assertFalse(service.result_delivery_authorized(result,publish,lambda _:False))
        self.reserve.assert_called_once()

def load_tests(loader,tests,pattern):
    return unittest.TestSuite(PolicyPublication(n) for n in ('test_policy_revoked_after_local_turn','test_policy_witness_does_not_reduce_live_scope','test_invalid_policy_revision_rejected','test_revocation_during_telemetry'))
