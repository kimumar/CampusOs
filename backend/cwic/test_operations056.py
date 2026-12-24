from datetime import timedelta, timezone as utc
from django.test import TestCase, override_settings
from django.utils import timezone
from django.contrib.auth import get_user_model
from .services import record_event
from .models import OperationalEventDay056, EventDelivery056, OperationRun, GovernanceRequest
from .operations_intelligence056 import consume, CONSUMER, governance_health, task_health, event_health
from .event_delivery056 import replay_dead
from accounts.models import SubscriptionPayment
from accounts.growth_intelligence056 import renewal_observations
from unittest.mock import patch

class Operations056(TestCase):
    def test_aggregate_exact_once_no_payload(self):
        e=record_event(key='synthetic-05606',kind='finance.payment_verified',payload={'private':'not copied'})
        self.assertEqual(event_health()['not_enrolled'],1)
        self.assertEqual(consume()['done'],1);self.assertEqual(consume()['done'],0)
        row=OperationalEventDay056.objects.get(day=e.created_at.astimezone(utc.utc).date(),kind=e.kind)
        self.assertEqual(row.count,1)
        self.assertFalse(replay_dead(EventDelivery056.objects.get(event=e,consumer=CONSUMER).pk,CONSUMER))
        self.assertEqual(event_health()['not_enrolled'],0)
    def test_unknown_version_and_kind(self):
        record_event(key='unknown-kind',kind='private.unknown',payload={})
        record_event(key='unknown-version',kind='finance.payment_verified',payload={},version=2)
        self.assertEqual(consume()['pending'],1)
        self.assertFalse(OperationalEventDay056.objects.exists())
        self.assertEqual(EventDelivery056.objects.count(),1)
    def test_health_and_governance(self):
        now=timezone.now()
        OperationRun.objects.create(task='synthetic',next_due=now-timedelta(hours=1),lease_until=now-timedelta(minutes=1))
        with patch('cwic.autopilot052.tasks',return_value={'synthetic':(60,lambda:None),'unseen':(60,lambda:None)}):
            states={x['task']:x['state'] for x in task_health(now)}
        self.assertEqual(states,{'synthetic':'abandoned lease','unseen':'not yet recorded'})
        user=get_user_model().objects.create_user(email='governance@example.test')
        row=GovernanceRequest.objects.create(user=user,kind='account_deletion',detail='Private request')
        GovernanceRequest.objects.filter(pk=row.pk).update(created_at=now-timedelta(days=31))
        data=governance_health(now);self.assertEqual(data['older_30_days'],1);self.assertEqual(data['pending_deletion'],1)
        self.assertNotIn('Private request',str(data))
    def test_renewal_observation_excludes_immature_intervals(self):
        now=timezone.now();user=get_user_model().objects.create_user(email='renewal@example.test')
        end=now-timedelta(days=10)
        SubscriptionPayment.objects.create(user=user,plan='monthly',external_reference='a-05606',amount_ngn=1000,verified=True,verified_at=end-timedelta(days=30),service_starts_at=end-timedelta(days=30),service_ends_at=end)
        SubscriptionPayment.objects.create(user=user,plan='quarterly',external_reference='b-05606',amount_ngn=3000,verified=True,verified_at=end-timedelta(days=1),service_starts_at=end,service_ends_at=end+timedelta(days=90))
        self.assertEqual(renewal_observations({'window':'30'},now),[('monthly',1,1,100.0),('quarterly',0,0,None)])

    def test_reversal_excludes_successor_from_clean_cohort(self):
        from .models import PaymentReversal055k
        now=timezone.now();u=get_user_model().objects.create_user(email='clean-cohort@example.test');owner=get_user_model().objects.create_superuser(email='clean-cohort-owner@example.test')
        end=now-timedelta(days=10)
        p=SubscriptionPayment.objects.create(user=u,plan='monthly',external_reference='clean-a',amount_ngn=1000,verified=True,verified_at=end-timedelta(days=30),service_starts_at=end-timedelta(days=30),service_ends_at=end)
        q=SubscriptionPayment.objects.create(user=u,plan='quarterly',external_reference='clean-b',amount_ngn=3000,verified=True,verified_at=end-timedelta(days=1),service_starts_at=end,service_ends_at=end+timedelta(days=90))
        PaymentReversal055k.objects.create(reference='clean-refund',payment=q,kind='refund',amount_kobo=100,revenue_kobo=0,deferred_kobo=100,evidence_sha256='a'*64,occurred_at=end+timedelta(days=1),recorded_by=owner)
        self.assertEqual(renewal_observations({'window':'30'},now),[('monthly',1,0,0.0),('quarterly',0,0,None)])
