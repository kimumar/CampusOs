"""Isolated ORM tests; no live services. Compare old/new query semantics."""
from datetime import timedelta, date
from django.test import TestCase
from django.utils import timezone
from .models import StudentUser, BusinessPolicyM09, RewardProgrammeActivationM14, InfrastructureReservationR97
from .policy_invalidation_m09_r33 import programme_snapshot
from .infra_reservation_r97 import overlay
from .retention_push_m08 import cooldown_events, KIND
from .business_rules_m09 import PROGRAMME_KEYS
from cwic.models import DomainEvent

class M6Queries(TestCase):
    def test_programme_snapshot_matches_previous_per_programme_queries(self):
        owner=StudentUser.objects.create_superuser(email='m6@example.test',password='synthetic-only-123!')
        now=timezone.now();policy=BusinessPolicyM09.objects.create(configuration={},effective_at=now,actor=owner,reason='fixture')
        for name in PROGRAMME_KEYS:
            for enabled,offset in [(True,-2),(False,-1),(True,-1),(False,2)]:
                RewardProgrammeActivationM14.objects.create(programme=name,policy=policy,actor=owner,reason='fixture',enabled=enabled,effective_at=now+timedelta(days=offset))
        now=timezone.now()
        expected={name:RewardProgrammeActivationM14.objects.filter(programme=name,effective_at__lte=now,created_at__lte=now).order_by('-effective_at','-pk').values_list('pk','policy_id','enabled').first() for name in sorted(PROGRAMME_KEYS)}
        with self.assertNumQueries(1):actual=programme_snapshot(now)
        self.assertEqual(actual,expected)
    def test_obligation_aggregate_preserves_cross_month_pending(self):
        now=timezone.now();month=date(now.year,now.month,1);prior=month-timedelta(days=1)
        rows=InfrastructureReservationR97.objects
        rows.create(key='old-pending',month=prior,amount_kobo=100,purpose='fixture',evidence='fixture')
        rows.create(key='settled-this-month',month=prior,amount_kobo=200,purpose='fixture',evidence='fixture',state='settled',settled_kobo=220,settled_at=now)
        rows.create(key='settled-old',month=prior,amount_kobo=300,purpose='fixture',evidence='fixture',state='settled',settled_kobo=300,settled_at=now.replace(day=1,hour=0,minute=0,second=0,microsecond=0)-timedelta(seconds=1))
        with self.assertNumQueries(1):actual=overlay(month)
        self.assertEqual(actual,(100,220))
    def test_cooldown_preserves_legacy_and_uncertain_events(self):
        for i,payload in enumerate(({'user':'example'},{'state':None},{'state':'attempt_reserved'},{'state':'send_started'},{'state':'pre_send_cancelled'})):
            DomainEvent.objects.create(key=f'm6-cooldown-{i}',kind=KIND,payload=payload)
        self.assertEqual(set(cooldown_events(timezone.now()).values_list('key',flat=True)),{f'm6-cooldown-{i}' for i in range(4)})
