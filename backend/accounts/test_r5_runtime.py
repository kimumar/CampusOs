"""Prepared ORM acceptance; requires native Django database runtime."""
from datetime import timedelta
from django.test import TestCase,override_settings
from django.utils import timezone
from cwic.models import University,Department,AcademicUnit,AcademicMembership
from .models import StudentUser,AmbassadorServicePeriodM12,AmbassadorApplicationM12,AmbassadorRosterChangeM12
from .business_rules_m09 import defaults
from .business_m09 import publish,appoint,respond
from .ambassador_lifecycle_m12 import transition
from .ambassador_roster_m12 import supervise_one,change

class R5Runtime(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner=StudentUser.objects.create_user(email='r5-owner@example.test',is_staff=True,is_superuser=True,email_verified=True)
        cls.a=StudentUser.objects.create_user(email='r5-a@example.test',email_verified=True)
        cls.b=StudentUser.objects.create_user(email='r5-b@example.test',email_verified=True)
        uni=University.objects.create(code='r5-u',name='Synthetic');dep=Department.objects.create(code='r5-d',name='Synthetic');unit=AcademicUnit.objects.create(university=uni,department=dep,faculty='Synthetic')
        for user in (cls.a,cls.b):AcademicMembership.objects.create(user=user,unit=unit,verified=True,level='100')
        cfg=defaults();cfg['founding_university_ids']=[uni.pk];publish(cls.owner,cfg,'Synthetic',0)
        cls.uni=uni
    def active(self):
        a=appoint(self.owner,self.a.pk,'lead','Terms');respond(self.a,a.pk,a.agreement_digest);return transition(self.owner,a.pk,'activate','Approved',timezone.now()+timedelta(days=7))
    def test_period_and_supervision(self):
        a=self.active();self.assertEqual(a.service_periods.count(),1)
        AcademicMembership.objects.filter(user=self.a).update(verified=False)
        self.assertTrue(supervise_one(a.pk));self.assertFalse(supervise_one(a.pk));a.refresh_from_db();self.a.refresh_from_db()
        self.assertEqual(a.state,'suspended');self.assertIsNone(self.a.ambassador_until);self.assertIsNotNone(a.service_periods.get().closed_at)
    def test_replacement(self):
        a=self.active()
        AmbassadorApplicationM12.objects.create(user=self.b,university=self.uni,preferred_role='lead',motivation='Synthetic',state='reserve',age_reviewed=True)
        b=change(self.owner,a.pk,self.b.pk,'lead','New terms','replacement','Screened replacement')
        a.refresh_from_db();self.assertEqual(a.state,'ended');self.assertEqual(b.state,'invited');self.assertEqual(AmbassadorRosterChangeM12.objects.get(previous=a).successor,b)
        self.assertIsNotNone(a.service_periods.get().closed_at)
    def test_invalid_transfer_atomic(self):
        a=self.active()
        with self.assertRaises(ValueError):change(self.owner,a.pk,self.a.pk,'lead','New terms','transfer','Same slot')
        a.refresh_from_db();self.assertEqual(a.state,'active');self.assertIsNone(a.service_periods.get().closed_at)
    def test_schedule_stale_after_manual_change(self):
        from unittest.mock import patch
        from .scheduled_features_m11 import schedule,apply_one
        from cwic.governance054 import set_feature
        from cwic.models import FeatureSwitch
        now=timezone.now();row=schedule(self.owner,'circles',self.uni.pk,False,now+timedelta(minutes=1),'Synthetic')
        set_feature(self.owner,'circles',self.uni.pk,True)
        with patch('accounts.scheduled_features_m11.timezone.now',return_value=now+timedelta(minutes=2)):
            self.assertFalse(apply_one(row.pk))
        row.refresh_from_db();self.assertEqual(row.state,'stale');self.assertTrue(FeatureSwitch.objects.get(feature='circles',university=self.uni).enabled)
    @override_settings(DEBUG=False,CW_M15_COMMERCIAL_POSTING_ENABLED=True,CW_OWNER_MFA_REQUIRED=True,CW_TRUST_REQUIRED=True,CWIC_CANDIDATE_ENABLED=True)
    def test_commercial_bank_journal_refund(self):
        import hashlib
        from cwic.models import BankStatementLine,FinanceAttachment,JournalEntry
        from .business_m09 import submit_lead,review_lead
        from .commercial_collection_m15 import sign,collect,refund,liability
        def doc(value):
            raw=value.encode();sha=hashlib.sha256(raw).hexdigest();FinanceAttachment.objects.create(sha256=sha,content=raw,content_type='text/plain',size=len(raw),uploaded_by=self.owner);return sha
        def bank(ref,amount):
            return BankStatementLine.objects.create(fingerprint=hashlib.sha256(ref.encode()).hexdigest(),bank_reference=ref,signed_kobo=amount,occurred_at=timezone.now(),imported_by=self.owner)
        a=self.active();lead=submit_lead(self.a,a.pk,'Synthetic advert','advertising','Delivered advertising',100000)
        review_lead(self.owner,lead.pk,'reviewed','Synthetic review')
        contract=sign(self.owner,lead.pk,100000,timezone.now(),doc('signed'),True)
        credit=bank('commercial-credit',100000);delivery=doc('delivered');evidence=doc('collected')
        settled=collect(self.owner,contract.pk,credit.pk,delivery,evidence,True)
        self.assertEqual(collect(self.owner,contract.pk,credit.pk,delivery,evidence,True).pk,settled.pk)
        self.assertEqual(liability(self.a)['outstanding_kobo'],15000);self.assertEqual(liability(self.a)['withdrawable_kobo'],0)
        debit=bank('commercial-refund',-50000);refund_doc=doc('refunded')
        r=refund(self.owner,settled.pk,debit.pk,refund_doc,True)
        self.assertEqual(refund(self.owner,settled.pk,debit.pk,refund_doc,True).pk,r.pk)
        self.assertEqual(liability(self.a)['outstanding_kobo'],7500)
        self.assertEqual(JournalEntry.objects.filter(reference__startswith='m15-commercial').count(),2)
