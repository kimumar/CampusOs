from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from django.contrib.auth import get_user_model
from .models import University,Department,AcademicUnit,AcademicMembership,RepresentativeGrant,AcademicCourse,CourseEnrollment,MembershipTransition,FinancialReportGrant
from .membership055c import transition
from .report_access055c import report_access
from django.test import RequestFactory

class SystemIntegration055C(TestCase):
    def setUp(self):
        U=get_user_model();self.owner=U.objects.create_superuser(email='owner055c@example.test',password='test-pass');self.student=U.objects.create_user(email='student055c@example.test',password='test-pass',email_verified=True)
    def test_transition_revokes(self):
        u=University.objects.create(code='u055c',name='U');d=Department.objects.create(code='d055c',name='D');unit=AcademicUnit.objects.create(university=u,department=d,faculty='F');member=AcademicMembership.objects.create(user=self.student,unit=unit,level='100',verified=True);c=AcademicCourse.objects.create(unit=unit,code='A',title='A',session='2026');e=CourseEnrollment.objects.create(member=member,course=c);g=RepresentativeGrant.objects.create(user=self.student,unit=unit,level='100',expires_at=timezone.now()+timedelta(days=1));
        with self.assertRaises(PermissionError):transition(actor=self.student,member_id=member.pk,unit=unit,level='200',verified=True,reason='review')
        transition(actor=self.owner,member_id=member.pk,unit=unit,level='200',verified=True,reason='review');e.refresh_from_db();g.refresh_from_db();member.refresh_from_db();self.assertFalse(e.active);self.assertFalse(g.active);self.assertEqual(member.level,'200');self.assertEqual(MembershipTransition.objects.count(),1)
    def test_reporting_scope(self):
        now=timezone.now();a=now-timedelta(days=30);b=now-timedelta(days=1);rf=RequestFactory()
        def request(start,end):
            r=rf.get('/control/cwic/reports/',{'start':start.isoformat(),'end':end.isoformat()});r.user=self.student;return report_access(r)
        self.assertEqual(request(a,b).status_code,403)
        g=FinancialReportGrant.objects.create(user=self.student,granted_by=self.owner,starts_at=now-timedelta(hours=1),expires_at=now+timedelta(hours=1),period_start=a,period_end=b)
        response=request(a,b);self.assertEqual(response.status_code,200);self.assertNotIn(b'equity_kobo',response.content);self.assertEqual(request(a-timedelta(days=1),b).status_code,403)
        g.active=False;g.save();self.assertEqual(request(a,b).status_code,403)

    def test_institutional_review(self):
        from .models import InstitutionalNoticeSource,InstitutionalNoticeCandidate,Announcement
        from .institution_discovery055c import publish_reviewed
        import hashlib
        u=University.objects.create(code='notice-u',name='U');source=InstitutionalNoticeSource.objects.create(university=u,name='Official feed',feed_url='https://example.edu/rss',allowed_hosts=['example.edu'],approved=True,permission_note='Owner reviewed public academic notice permission')
        digest=hashlib.sha256(b'Calendar\nRead calendar').hexdigest();candidate=InstitutionalNoticeCandidate.objects.create(source=source,title='Calendar',body='Read calendar',source_url='https://example.edu/calendar',content_sha256=digest,fetched_at=timezone.now())
        with self.assertRaises(PermissionError):publish_reviewed(self.student,candidate.pk,digest)
        for key in (digest,'0'*64):
            with self.assertRaises(PermissionError):publish_reviewed(self.owner,candidate.pk,key)
        candidate.refresh_from_db();self.assertEqual(candidate.status,'review');self.assertEqual(Announcement.objects.count(),0)
    def test_payout_matching(self):
        from accounts.models import ReferralPartner,SubscriptionPayment,ReferralReward
        from .models import BankStatementLine,FinanceAttachment,JournalEntry,PayoutBankMatch
        from .services import post_journal
        from .payout_match055c import match_payout
        import hashlib
        now=timezone.now()-timedelta(minutes=1);partner=ReferralPartner.objects.create(name='Partner',university='U055C',code='test055c')
        payment=SubscriptionPayment.objects.create(user=self.student,plan='monthly',external_reference='pay055c',amount_ngn=1000,verified=True,verified_at=now)
        reward=ReferralReward.objects.create(user=self.student,partner=partner,payment=payment,amount_ngn='200.00',paid_out=True,paid_at=now,payout_reference='bank055c')
        post_journal(reference=f'payout:{reward.pk}',occurred_at=now,description='Recorded payout; bank match outstanding',lines=[('partner_payable',20000,0),('payout_clearing',0,20000)])
        raw=b'%PDF-test';digest=hashlib.sha256(raw).hexdigest();FinanceAttachment.objects.create(sha256=digest,content=raw,content_type='application/pdf',size=len(raw),uploaded_by=self.owner)
        line=BankStatementLine.objects.create(fingerprint='a'*64,bank_reference='bank055c',signed_kobo=-20000,occurred_at=now,imported_by=self.owner)
        data=dict(statement_id=line.pk,reference='review055c',reward_ids=[reward.pk],evidence=digest)
        with self.assertRaises(PermissionError):match_payout(actor=self.student,**data)
        row=match_payout(actor=self.owner,**data);self.assertEqual(match_payout(actor=self.owner,**data).pk,row.pk);self.assertEqual(PayoutBankMatch.objects.count(),1)
        self.assertEqual(JournalEntry.objects.filter(reference=f'bank-payout:{row.pk}').count(),1)
        with self.assertRaises(ValueError):match_payout(actor=self.owner,**(data|{'reference':'other'}))
