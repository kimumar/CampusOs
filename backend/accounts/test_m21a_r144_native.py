"""Disposable HTTP and enrollment integration tests; no live activation or transfer."""
from unittest.mock import patch
from django.test import TestCase,Client,override_settings
from django.urls import reverse
from . import group_d_r70 as d
from . import test_group_d_r70_native as fixtures
from .competition_enrollment_r144 import listing
from cwic.assistant_contract_r136 import Authority,ContractDenied,deterministic

@override_settings(DEBUG=True,CW_TRUST_ENABLED=False,CW_TRUST_REQUIRED=False)
class CompetitionR144Native(TestCase):
    evidence=fixtures.GroupD70Native.evidence
    competition=fixtures.GroupD70Native.competition

    def setUp(self):
        fixtures.GroupD70Native.setUp(self)
        for path in ('accounts.group_d_r70.enabled','accounts.academic_workspace_r141.permits_feature_content','accounts.student_web_r133.UserRateThrottle.allow_request'):
            p=patch(path,return_value=True);p.start();self.addCleanup(p.stop)
        p=patch('accounts.group_d_r70.funding',return_value=10000);p.start();self.addCleanup(p.stop)
        self.cid,_,_=self.competition()
        from .integrity_r151 import configure
        configure(self.owner,self.cid,review_digest=self.evidence("Synthetic protected rules reviewed"))

    def test_browser_enrollment_and_replay(self):
        c=Client();c.force_login(self.student);url=reverse('cw_student_competitions_r144');r=c.get(url,secure=True)
        self.assertEqual(r.status_code,200);self.assertIn('no-store',r['Cache-Control'])
        row=r.context['competitions'][0];self.assertTrue(row['can_join'])
        data={'action':'join','consent':'yes','id':self.cid,'integrity_ack':row['integrity']['digest'],'revision':row['revision'],'account_marker':r.context['form_marker']}
        self.assertEqual(c.post(url,{**data,'revision':'1:1:0'},secure=True).status_code,400)
        self.assertEqual(c.post(url,{**data,'integrity_ack':''},secure=True).status_code,400)
        self.assertEqual(d.events('entrant',self.cid).count(),0)
        self.assertEqual(c.post(url,data,secure=True).status_code,302)
        self.assertEqual(c.post(url,data,secure=True).status_code,400)
        self.assertEqual(d.events('entrant',self.cid).count(),1)
        c.force_login(self.other);self.assertEqual(c.post(url,data,secure=True).status_code,403)
    def test_status_and_role(self):
        row=listing(self.student,status_only=True)['competitions'][0]
        self.assertNotIn('criteria',row);self.assertNotIn('teams',row)
        a=Authority(str(self.student.pk),'r',frozenset({'connect'}))
        self.assertEqual(deterministic('competition.status.read',{'limit':1},a,a,user=self.student)['competitions'][0]['id'],self.cid)
        with self.assertRaises(ContractDenied):deterministic('competition.status.read',{'limit':1},a,a,user=self.other)
        self.assertEqual(listing(self.merchant)['competitions'],[])
        with self.assertRaises(PermissionError):d.join(self.merchant,self.cid)
    def test_current_revocation(self):
        with patch('accounts.academic_workspace_r141.permits_feature_content',return_value=False):
            with self.assertRaises(PermissionError):d.join(self.student,self.cid)
            with self.assertRaises(PermissionError):listing(self.student)
