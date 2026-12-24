"""Run existing membership orchestration with a synthetic repository; ORM acceptance stays pending."""
import unittest
from datetime import datetime,timezone
from types import SimpleNamespace as NS
from unittest.mock import Mock
from scripts.test_m30c_r205 import extract
from accounts.community_ambassador_rules_m48a import (
    CONSENT_VERSION, CONSENT_TEXT, CONSENT_SHA256, validate_consent,
    validate_cohort, membership_action, validate_lifecycle,
)

NOW=datetime(2026,12,15,tzinfo=timezone.utc)

class MembershipSource(unittest.TestCase):
    def setUp(self):
        self.a=NS(pk='student-a',ambassador_until=None,paid_until=None)
        self.b=NS(pk='student-b',ambassador_until=None,paid_until=None)
        self.owner=NS(pk='owner'); self.row=None
        self.binding=NS(unit_id=11,unit=NS(university_id=2))
        self.cohort=NS(pk=5,university_id=2,enabled=True,capacity=1)
        self.count=0; self.alumni=False
        self.audit=Mock(); self.guard=Mock(side_effect=lambda u,**kw:u)
        self.manager=Mock(); self.cohorts=Mock(); self.cohorts.select_for_update.return_value.filter.return_value.first.side_effect=lambda:self.cohort
        self.manager.filter.side_effect=self.query
        self.manager.create.side_effect=self.create
        self.manager.select_for_update.return_value.get.side_effect=lambda **kw:self.row
        self.manager.values_list.return_value.get.side_effect=lambda **kw:(self.a.pk,self.cohort.pk)
        self.users=Mock(); self.users.select_for_update.return_value.get.return_value=self.a
        self.cohorts.select_for_update.return_value.get.return_value=self.cohort
        def owner(u,**kw):
            if u is not self.owner:raise PermissionError('Owner only')
        self.fn=extract({'join','leave','lifecycle'},dict(
            transaction=NS(atomic=lambda fn:fn), timezone=NS(now=lambda:NOW),
            CONSENT_VERSION=CONSENT_VERSION, CONSENT_TEXT=CONSENT_TEXT,CONSENT_SHA256=CONSENT_SHA256,
            validate_consent=validate_consent,membership_action=membership_action,validate_lifecycle=validate_lifecycle,
            _current_student=self.guard,_binding=lambda *a,**kw:self.binding,
            _current=lambda u,**kw:self.row if self.row and self.row.user is u and self.row.state in ('active','suspended') else None,
            Cohort=NS(objects=self.cohorts),Membership=NS(objects=self.manager),StudentUser=NS(objects=self.users),
            audit=self.audit,owner=owner,OPEN=('active','suspended'),_eligible=lambda u,b,c,r:bool(b and c.enabled and b.unit_id==r.academic_unit_id),
        ),path='backend/accounts/community_ambassador_m48a.py')
    def query(self,**kw):
        q=Mock();q.exists.return_value=self.alumni if kw.get('state')=='alumni' else False
        q.count.return_value=self.count
        q.exclude.return_value.exists.return_value=False
        q.exclude.return_value.filter.return_value.exists.return_value=False
        return q
    def create(self,**kw):
        self.row=NS(**kw,pk=17,state='active',cohort_id=kw['cohort'].pk,revision=1,role='',role_scope='',ended_at=None,save=Mock())
        self.count=1
        return self.row
    def join(self,u=None,version=CONSENT_VERSION,digest=CONSENT_SHA256,accepted=True):
        return self.fn['join'](u or self.a,version,digest,accepted)
    def test_exact_consent_is_persisted_and_idempotent(self):
        row=self.join();self.assertIs(self.join(),row);self.manager.create.assert_called_once()
        self.assertEqual((row.consent_version,row.consent_sha256,row.consent_text),(CONSENT_VERSION,CONSENT_SHA256,CONSENT_TEXT))
        self.guard.assert_called_with(self.a,lock=True,joining=True)
        self.audit.assert_called_once();self.assertEqual(self.audit.call_args.args[0],'community_membership_joined')
        self.assertIsNone(self.a.ambassador_until);self.assertIsNone(self.a.paid_until)
    def test_denied_join_never_creates_record(self):
        for version,digest,accepted in [('old',CONSENT_SHA256,True),(CONSENT_VERSION,'0'*64,True),(CONSENT_VERSION,CONSENT_SHA256,False)]:
            with self.assertRaises(ValueError):self.join(version=version,digest=digest,accepted=accepted)
        self.manager.create.assert_not_called();self.audit.assert_not_called();self.guard.assert_not_called()
        self.binding=None
        with self.assertRaises(ValueError):self.join()
        self.manager.create.assert_not_called()
    def test_capacity_institution_and_suspension(self):
        row=self.join()
        with self.assertRaises(ValueError):self.join(self.b)
        self.binding.unit_id=12
        with self.assertRaises(ValueError):self.join()
        self.binding.unit_id=11;row.state='suspended'
        with self.assertRaises(ValueError):self.join()
        self.manager.create.assert_called_once()
    def test_leave_and_alumni_remove_roles_without_mutating_account(self):
        row=self.join();row.role='lead';row.role_scope='department'
        with self.assertRaises(PermissionError):self.fn['lifecycle'](self.a,row.pk,'alumni',row.revision,'Not owner')
        self.assertEqual(row.role,'lead')
        with self.assertRaises(ValueError):self.fn['lifecycle'](self.owner,row.pk,'alumni',row.revision-1,'Stale')
        self.fn['lifecycle'](self.owner,row.pk,'alumni',row.revision,'Graduation reviewed')
        self.assertEqual((row.state,row.role,row.role_scope,row.ended_at),('alumni','','',NOW));self.assertIsNone(self.a.ambassador_until)
        self.alumni=True
        with self.assertRaises(ValueError):self.join()
        self.alumni=False;self.count=0;row=self.join();row.role='growth';row.role_scope='campus'
        self.fn['leave'](self.a)
        self.assertEqual((row.state,row.role,row.role_scope,row.ended_at),('withdrawn','','',NOW));self.assertIsNone(self.a.paid_until)

if __name__=='__main__':unittest.main()
