"""Native ORM acceptance: actual prospective activation and immutable snapshots."""
from datetime import timedelta
from django.test import TestCase,override_settings
from django.utils import timezone
from django.urls import reverse
from .models import (StudentUser,BusinessPolicyM09,RewardProgrammeActivationM14,
    PersonalPolicyActivationM13,WithdrawalMinimumActivationM14,CampusBusinessSettings)
from .business_m09 import publish,publish_owner_configuration
from .business_rules_m09 import defaults
from .withdrawal_policy_m14 import active_minimum
from .financial_core_m14 import activation_for
from .policy_runtime_m09 import effective_consumer_status

@override_settings(DEBUG=False,CW_M14_FINANCIAL_CORE_ENABLED=True,CW_M13_PERSONAL_POLICY_ENABLED=True,
    CW_OWNER_MFA_REQUIRED=True,CW_TRUST_REQUIRED=True,CWIC_CANDIDATE_ENABLED=True,
    CW_STUDENT_CASH_REFERRALS='all',CW_STUDENT_WITHDRAWALS_ENABLED=True)
class M09OwnerPropagation(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('m09-r29-owner@example.test','TestOnly-R29-Password!')
        self.old=publish(self.owner,defaults(),'Synthetic original policy',0)
        for name in ('campus','achievement','profit','personal_ledger','unified_withdrawals'):
            RewardProgrammeActivationM14.objects.create(programme=name,policy=self.old,enabled=name!='profit',actor=self.owner,reason='Fixture prior approval',effective_at=timezone.now()-timedelta(seconds=1))
        PersonalPolicyActivationM13.objects.create(policy=self.old,actor=self.owner,reason='Fixture prior approval')
        WithdrawalMinimumActivationM14.objects.create(policy=self.old,actor=self.owner,reason='Fixture minimum',minimum_kobo=100000)
    def test_atomic_prospective_advance_no_enable_or_reprice(self):
        old_at=timezone.now();p=defaults();p.update(campus_share_bps=900,achievement_tiers=[[25,300000]],annual_profit_share_bps=1000,ordinary_commissions=[6000],minimum_payout_kobo=150000)
        new=publish_owner_configuration(self.owner,p,'Reviewed prospective changes',self.old.pk)
        self.assertIsNone(activation_for('campus'))
        self.assertEqual(activation_for('achievement').policy_id,new.pk)
        self.assertEqual(activation_for('achievement',old_at).policy_id,self.old.pk)
        self.assertIsNone(activation_for('profit'))
        self.assertEqual(active_minimum()[1],150000)
        self.assertEqual(PersonalPolicyActivationM13.objects.latest('pk').policy_id,new.pk)
        self.old.refresh_from_db();self.assertEqual(self.old.configuration,defaults())
        self.assertEqual(WithdrawalMinimumActivationM14.objects.filter(policy=self.old).get().minimum_kobo,100000)
        self.assertEqual(effective_consumer_status()['consumers']['campus']['state'],'inactive')
        self.assertEqual(CampusBusinessSettings.current().monthly_price_ngn,700)
    def test_price_mutation_refused_and_future_policy_queued(self):
        p=defaults();p['monthly_price_kobo']=100000
        with self.assertRaises(ValueError):publish_owner_configuration(self.owner,p,'Forbidden',self.old.pk)
        from .scheduled_policy_m09_r31 import status
        row=publish_owner_configuration(self.owner,defaults(),'Future',self.old.pk,timezone.now()+timedelta(days=1))
        self.assertEqual(status()['id'],row.pk)
        self.assertEqual(BusinessPolicyM09.objects.count(),1)
    def test_pending_reward_activation_prevents_partial_publish(self):
        RewardProgrammeActivationM14.objects.create(programme='achievement',policy=self.old,enabled=True,actor=self.owner,reason='Fixture future',effective_at=timezone.now()+timedelta(days=1))
        p=defaults();p['achievement_tiers']=[[25,300000]]
        with self.assertRaises(ValueError):publish_owner_configuration(self.owner,p,'Conflict',self.old.pk)
        self.assertEqual(BusinessPolicyM09.objects.count(),1)
    def test_dynamic_legal_disclosure_follows_local_snapshot(self):
        b=CampusBusinessSettings.current();b.monthly_price_ngn=700;b.monthly_sales_enabled=False;b.save(update_fields=['monthly_price_ngn','monthly_sales_enabled'])
        response=self.client.get(reverse('cw_terms_of_service'))
        self.assertContains(response,'Subsequent monthly price: ₦700')
        self.assertNotContains(response,'₦1,000 per month')
        self.assertContains(response,'New sales are unavailable')
    def test_profit_component_allocation_posts_separate_balanced_journals(self):
        from .models import AmbassadorAppointmentM12,AmbassadorServicePeriodM12,AnnualProfitShareCloseM14
        from .financial_core_m14 import approve_profit_close
        from cwic.models import University,FinanceClose
        now=timezone.now();start=now-timedelta(days=370);end=now-timedelta(days=5)
        FinanceClose.objects.update_or_create(pk=1,defaults={'closed_before':end})
        university=University.objects.create(code='m09-r29-profit-fixture',name='Synthetic profit fixture')
        appointments=[]
        for role in ('lead','growth'):
            student=StudentUser.objects.create_user(email=f'm09-r29-{role}@example.test',password='TestOnly-R29-Password!')
            a=AmbassadorAppointmentM12.objects.create(user=student,university=university,role=role,state='active',agreement_text='Synthetic fixture',agreement_digest='a'*64,appointed_by=self.owner,accepted_at=start-timedelta(days=1),activated_at=start,service_until=now+timedelta(days=5),policy=self.old)
            AmbassadorServicePeriodM12.objects.create(appointment=a,starts_at=start,expires_at=now+timedelta(days=5))
            appointments.append(a)
        close=AnnualProfitShareCloseM14.objects.create(period_start=start,period_end=end,policy=self.old,eligible_profit_kobo=100000,reserve_kobo=0,pool_kobo=7500,evidence_sha256='a'*64,prepared_by=self.owner)
        rows=[{'appointment_id':appointments[0].pk,'amount_kobo':4500,'individual_kobo':4500,'team_kobo':0},
              {'appointment_id':appointments[1].pk,'amount_kobo':3000,'individual_kobo':0,'team_kobo':3000}]
        result=approve_profit_close(self.owner,close.pk,rows,'Synthetic reviewed allocation',attested=True)
        self.assertEqual(result.state,'allocated')
        allocations=list(result.allocations.select_related('ledger_entry__journal_entry'))
        self.assertEqual(len(allocations),2)
        self.assertEqual(len({a.ledger_entry.journal_entry_id for a in allocations}),2)
        self.assertEqual(sum(a.amount_kobo for a in allocations),7500)
        self.assertEqual(sum(a.ledger_entry.metadata['individual_kobo'] for a in allocations),4500)
