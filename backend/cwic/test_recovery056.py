from datetime import timedelta
from hashlib import sha256
from unittest.mock import patch
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from .models import OperationRun,TaskRecovery056,ReplayApproval056,EventDelivery056,PublicSourceCache056,OperationalEventDay056
from .services import record_event
from .operations_intelligence056 import CONSUMER,consume
from .recovery056 import begin_cycle,finish_cycle,cycle_health,observe_task,repair_cache,approve_replay,sweep

class Recovery056(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user(email='recovery-owner@example.test',is_staff=True,is_superuser=True)
        self.student=get_user_model().objects.create_user(email='recovery-student@example.test')
    def receipt(self,version=1):
        event=record_event(key=f'replay056-{version}',kind='finance.payment_verified',payload={'private':'not copied'},version=version)
        return EventDelivery056.objects.create(event=event,consumer=CONSUMER,status='dead',attempts=6)
    def test_cycle_fencing(self):
        a=begin_cycle();b=begin_cycle()
        self.assertFalse(finish_cycle(a));self.assertTrue(finish_cycle(b));self.assertEqual(cycle_health()['state'],'recent completed cycle')
    def test_recovery_observation(self):
        now=timezone.now();row=OperationRun.objects.create(task='operational_event_aggregation',next_due=now-timedelta(minutes=20),failures=2)
        self.assertEqual(observe_task(row.task,True,now),'open')
        self.assertIsNone(TaskRecovery056.objects.get(task=row.task).verified_at)
        from .task_control_m07 import claim,track,complete_claim
        claimed=claim(row.task,timezone.now(),'recovery-test')
        with track(row.task,claimed.lease_id,claimed.lease_fencing_token) as returned:returned.update(interval=3600,summary={'done':1})
        self.assertTrue(complete_claim(claimed,claimed.lease_id,finished=timezone.now(),interval=3600,summary={'done':1}))
        row.refresh_from_db()
        self.assertEqual(observe_task(row.task,True,timezone.now()),'verified')
        self.assertEqual(TaskRecovery056.objects.get(task=row.task).success_at,row.last_success)
    def test_cache_repair(self):
        for slot,digest in [(1,'bad'),(2,sha256(b'good').hexdigest())]:
            PublicSourceCache056.objects.create(slot=slot,key=str(slot)*64,body=b'good',digest=digest,checked_at=timezone.now())
        self.assertEqual(repair_cache(),{'corrupt_cache_removed':1,'absence_verified_in_transaction':1})
        self.assertEqual(list(PublicSourceCache056.objects.values_list('pk',flat=True)),[2]);self.assertEqual(repair_cache()['corrupt_cache_removed'],0)
    def test_approved_replay_is_once_and_verified(self):
        row=self.receipt()
        with self.assertRaises(PermissionError):approve_replay(self.student,row.pk)
        with self.assertRaises(ValueError):approve_replay(self.owner,self.receipt(2).pk)
        approval=approve_replay(self.owner,row.pk)
        self.assertIsNone(approval.verified_at)
        with self.assertRaises(ValueError):approve_replay(self.owner,row.pk)
        self.assertEqual(consume()['done'],1)
        with patch('cwic.autopilot052.tasks',return_value={}):sweep()
        approval.refresh_from_db();self.assertIsNotNone(approval.verified_at)
        self.assertEqual(OperationalEventDay056.objects.get().count,1)
    @override_settings(CW_OWNER_MFA_REQUIRED=False)
    def test_post_denied_without_mfa(self):
        if not settings.CWIC_CANDIDATE_ENABLED:self.skipTest('CWIC disabled')
        row=self.receipt();self.client.force_login(self.owner)
        url=reverse('cw_owner_replay056',args=[row.pk])
        self.assertEqual(self.client.post(url,{'confirm':'yes'}).status_code,403)
        self.assertEqual(self.client.get(url).status_code,405)
        self.assertFalse(ReplayApproval056.objects.exists())

    @override_settings(CW_OWNER_MFA_REQUIRED=True)
    def test_fresh_mfa_and_confirmation(self):
        if not settings.CWIC_CANDIDATE_ENABLED:self.skipTest('CWIC disabled')
        import time
        from .models import OwnerMFA
        row=self.receipt(); self.client.force_login(self.owner)
        mfa=OwnerMFA.objects.create(user=self.owner,encrypted_secret='synthetic-unused')
        session=self.client.session;session['cw_owner_mfa']={'uid':str(self.owner.pk),'generation':str(mfa.generation),'at':int(time.time())};session.save()
        url=reverse('cw_owner_replay056',args=[row.pk])
        self.assertEqual(self.client.post(url,{}).status_code,400)
        self.assertEqual(self.client.post(url,{'confirm':'yes'}).status_code,302)
        self.assertEqual(self.client.post(url,{'confirm':'yes'}).status_code,409)
        self.assertEqual(ReplayApproval056.objects.count(),1)
