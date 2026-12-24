"""Portable M35C capability tests; fake host data is not kernel acceptance."""
import json
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch,Mock
from contextlib import nullcontext
import threading
import unittest
from cwic import capacity_rules_m27b as c, resource_isolation_m35c as iso
from cwic.resource_limits_r98 import check_lane_capacity
from accounts.infra_budget_rules_r96 import budget
from cwic.adaptive_compute_rules_m35a import InferenceQueueError
from cwic import model_admission_r96 as adm
from cwic import inference_gateway_r136 as gateway
from cwic import inference_budget_r158 as ib
from test_m18a_r136 import synthetic_reservations
from cwic.model_identity_r180 import MODEL
from test_m35a_queue import POLICY, RECORD, NOW
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
M=1024*1024
KERNEL={'memory.max':str(4096*M),'memory.high':str(3584*M),'memory.swap.max':'0','cpu.max':'100000 100000','pids.max':'128','io.max':'8:1 rbps=67108864 wbps=16777216 riops=512 wiops=256'}
SERVICE={'MainPID':'51','ControlGroup':'/system.slice/campuswalk-ollama.service','ProtectSystem':'strict','ProtectHome':'read-only','NoNewPrivileges':'yes','Restart':'no','IPAddressAllow':'127.0.0.0/8 ::1/128','IPAddressDeny':'0.0.0.0/0 ::/0','StandardOutput':'null','StandardError':'null','ProtectKernelTunables':'yes','ProtectControlGroups':'yes','RestrictNamespaces':'yes'}
POLICY={**POLICY,'runtime_sha256':'f'*64,'model':MODEL}
REVIEW={'schema':1,'owner_reviewed':True,'m47b_reviewed':True,'m47c_reviewed':True,'kernel_enforcement_reviewed':True,'egress_reviewed':True,'disk_isolation_reviewed':True,'host_identity':'host','boot_id':'boot','cgroup_inode':50,'daemon_pid':51,'daemon_start_ticks':52,'runtime_sha256':'f'*64,'runtime_version':POLICY['runtime_version'],'model_digest':POLICY['digest'],'acceptance_sha256':POLICY['evidence_sha256'],'release_commit':POLICY['release_commit'],'expires_at':RECORD['expires_at'],'io_devices':['8:1']}

def mounts():
    return '1 0 8:1 / / ro - ext4 /dev/sda1 ro\n'+'\n'.join(f'{i} 1 0:{i} / {name} rw,nosuid,nodev,noexec - tmpfs tmpfs rw,size=65536k' for i,name in enumerate(('/tmp','/var/tmp','/dev/shm'),2))

class OwnerPolicy(unittest.TestCase):
    def test_proposed_defaults_and_active_boundaries(self):
        self.assertEqual(c.validated_targets(c.TARGET_DEFAULT),c.TARGET_DEFAULT)
        self.assertEqual([c.DEFAULT[k] for k in ('core_free','core_plus','promo_daily','promo_monthly','plus_daily','plus_monthly')],[30,150,0,0,10,200])
        for change in ({'core_plus':501},{'core_plus':True},{'plus_daily':6},{'plus_monthly':101},{'plus_daily':-1},{'activation':True},{'profile_seconds':{'simple':1,'standard':15,'advanced':30,'complex':60}},{'profile_seconds':{'simple':120,'standard':15,'advanced':30,'complex':60}}):
            with self.subTest(change=change),self.assertRaises(ValueError):c.validated_targets({**c.TARGET_DEFAULT,**change})
        with self.assertRaises(ValueError):c.validated({**c.DEFAULT,'core_plus':300})
    def test_calibration_floor_and_fallback(self):
        targets={**c.TARGET_DEFAULT,'profile_seconds':{'simple':15,'standard':30,'advanced':60,'complex':120}}
        self.assertEqual(c.conservative_profile('simple',10,targets),15)
        self.assertEqual(c.conservative_profile('simple',None,targets),120)
        self.assertEqual(c.conservative_profile('complex',120,c.TARGET_DEFAULT),120)
        stages=(('moderation_in',10,10),('draft',20,20),('moderation_out',30,30))
        with patch.object(ib,'_protected_adaptive_record',return_value=(RECORD,'d'*64,'host')),patch('cwic.capacity_m27b.configuration',return_value=(2,c.DEFAULT,targets)):
            self.assertEqual(ib.adaptive_profile(POLICY,stages,3,now=NOW),(15,'d'*64))
        with patch.object(ib,'_protected_adaptive_record',return_value=(None,None,None)):
            self.assertEqual(ib.adaptive_profile(POLICY,stages,3,now=NOW),(120,None))
    def test_hard_cost_cap(self):
        self.assertTrue(budget(490000,10000,0,500000,0)['admission_allowed'])
        self.assertFalse(budget(490000,10000,1,500000,0)['admission_allowed'])
        self.assertFalse(budget(0,0,0,500001,0)['admission_allowed'])

class Resources(unittest.TestCase):
    def test_shed_free_and_discovery_before_plus(self):
        mild=[(85,1,100,55)]
        check_lane_capacity(300*M,85,mild,'paid_academic')
        for lane in ('free_promo','career_discovery','owner_optional','support_optional','staging_benchmark'):
            with self.assertRaises(ValueError):check_lane_capacity(300*M,85,mild,lane)
        for bad in [(300*M,90,mild),(127*M,30,[(20,1,100,10)]),(300*M,None,mild),(300*M,30,[(20,1,100,None)]),(300*M,30,[(20,90,100,10)])]:
            with self.assertRaises(ValueError):check_lane_capacity(*bad,'paid_academic')
        for lane in ('paid_academic','free_promo','career_discovery'):check_lane_capacity(300*M,20,[(30,1,100,10)],lane)
    def test_kernel_finite_limits_and_headroom(self):
        self.assertEqual(iso.check_kernel(KERNEL,['8:1'],16*1024*M,4,4096*M)['pids_max'],128)
        for changes in ({'memory.max':'max'},{'memory.high':'max'},{'memory.swap.max':'max'},{'cpu.max':'max 100000'},{'cpu.max':'200000 100000'},{'pids.max':'129'},{'io.max':'8:1 rbps=max wbps=1 riops=1 wiops=1'},{'io.max':'8:1 rbps=1 wbps=1 riops=1 wiops=1\n8:2 rbps=1 wbps=1 riops=1 wiops=1'},{'io.max':'8:1 rbps=1 wbps=1 riops=1 riops=1'}):
            with self.subTest(changes=changes),self.assertRaises(iso.IsolationDenied):iso.check_kernel({**KERNEL,**changes},['8:1'],16*1024*M,4,4096*M)
        for mem,cpu,config in [(4096*M,4,4096*M),(16*1024*M,1,4096*M),(16*1024*M,4,2048*M)]:
            with self.assertRaises(iso.IsolationDenied):iso.check_kernel(KERNEL,['8:1'],mem,cpu,config)
    def test_mounts_and_service(self):
        iso._mount_limits(mounts());self.assertTrue(iso.service_valid(SERVICE,51))
        for value in (mounts().replace('size=65536k','size=65537k'),mounts().replace('/ / ro','/ / rw'),mounts()+'\n9 1 8:2 / /home rw - ext4 /dev/sda2 rw',mounts().replace('/dev/shm','/missing')):
            with self.assertRaises(iso.IsolationDenied):iso._mount_limits(value)
        for change in ({'IPAddressDeny':''},{'IPAddressAllow':'0.0.0.0/0 ::/0'},{'Restart':'always'},{'MainPID':'52'},{'ProtectSystem':'no'},{'NoNewPrivileges':'no'}):
            self.assertFalse(iso.service_valid({**SERVICE,**change},51))
    def test_review_bound_to_real_authority(self):
        self.assertTrue(iso.reviewed(REVIEW,POLICY,'host','boot',NOW))
        for change in ({'owner_reviewed':False},{'m47b_reviewed':False},{'m47c_reviewed':False},{'egress_reviewed':False},{'disk_isolation_reviewed':False},{'kernel_enforcement_reviewed':False},{'host_identity':'other'},{'boot_id':'stale'},{'release_commit':'bad'},{'model_digest':'bad'},{'io_devices':['8:1','8:1']},{'io_devices':['/etc']},{'daemon_pid':1},{'expires_at':'2020-01-01T00:00:00Z'}):
            self.assertFalse(iso.reviewed({**REVIEW,**change},POLICY,'host','boot',NOW))
        with patch.object(iso.sys,'platform','win32'):
            with self.assertRaises(iso.IsolationDenied):iso._read_group(REVIEW,4096*M)
        with patch.object(iso,'_review',side_effect=ValueError('missing')):
            with self.assertRaises(iso.IsolationDenied):iso.require_isolation(POLICY)
    def test_existing_web_threads_fail_fast_and_recover(self):
        sem=threading.BoundedSemaphore(1)
        with patch.object(adm,'_MODEL_THREADS',sem),patch('cwic.capacity_m27b.ticket',return_value=nullcontext(0)) as ticket,patch('cwic.capacity_m27b.permit'),patch('cwic.capacity_m27b.telemetry'),patch.object(adm,'_admission',side_effect=lambda *a,**k:nullcontext(lambda:None)):
            with adm.admission():
                with self.assertRaises(InferenceQueueError):
                    with adm.admission():pass
                self.assertEqual(ticket.call_count,1)
            with adm.admission():pass
            self.assertEqual(ticket.call_count,2)
            with self.assertRaises(ValueError):
                with adm.admission():raise ValueError('synthetic failure')
            with adm.admission():pass
    def test_real_release_transport_needs_isolation_and_peer(self):
        with synthetic_reservations() as raw:
            policy={**raw,'release_commit':'a'*40}
            with patch('cwic.model_policy_r99.configured_policy',return_value=policy),patch.object(iso,'require_isolation',side_effect=iso.IsolationDenied('missing')) as guard,adm._fenced(lambda:None) as fence:
                with self.assertRaises(iso.IsolationDenied):
                    with gateway.scope('paid_academic',MODEL,fence=fence,authorize=lambda:True,maximum=1,policy=policy,account='a',request_id=str(uuid4())):pass
                guard.assert_called_once_with(policy)
            isolation=Mock()
            with patch('cwic.model_policy_r99.configured_policy',return_value=policy),patch.object(iso,'require_isolation',return_value=isolation),adm._fenced(lambda:None) as fence:
                with gateway.scope('paid_academic',MODEL,fence=fence,authorize=lambda:True,maximum=1,policy=policy,account='a',request_id=str(uuid4())):
                    con=Mock();con._tunnel_host=None;con.sock=Mock()
                    gateway.contained_transport_peer(con);isolation.verify_peer.assert_called_once_with(con.sock)
                    isolation.check.side_effect=iso.IsolationDenied('changed')
                    with self.assertRaises(iso.IsolationDenied):gateway.check_active_transport()
                    isolation.check.side_effect=None
    def test_existing_deployment_bounds_no_new_service(self):
        raw=(ROOT/'deploy048/compose.yml').read_text();self.assertIn("'--worker-class', 'gthread', '--threads', '4'",raw)
        self.assertEqual(raw.count('mem_limit: 768m'),3)
        self.assertEqual(raw.count('pids_limit: 64'),3)
        dropin=(ROOT/'deploy048/model-resource-limits-m35c.conf').read_text()
        for item in ('MemoryMax=4096M','MemorySwapMax=0','CPUQuota=100%','TasksMax=128','IPAddressDeny=any','IPAddressAllow=localhost','OLLAMA_NUM_PARALLEL=1','Restart=no'):
            self.assertIn(item,dropin)
        self.assertNotIn('ExecStart=',dropin)

if __name__=='__main__':unittest.main()
