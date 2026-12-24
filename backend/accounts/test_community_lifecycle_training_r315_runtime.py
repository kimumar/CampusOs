"""Staged nonproduction Django acceptance. Never execute against production data."""
from django.test import TestCase,RequestFactory,override_settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from cwic.models import AcademicMembership,AcademicUnit,Department,University
from . import community_ambassador_m48a as community,community_training_m48b as training,community_credential_m48b as credential
from .community_ambassador_rules_m48a import CONSENT_VERSION,CONSENT_SHA256
from .community_training_rules_m48b import MODULES,digest
from .community_credential_rules_m48b import CONSENT_DIGEST
from .models import CommunityTrainingProgressM48B as Progress,CommunityTrainingCredentialM48B as Credential,AmbassadorAppointmentM12,AmbassadorApplicationM12
from unittest.mock import patch

@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=False)
class CommunityLifecycleTrainingRuntime(TestCase):
    @classmethod
    def setUpTestData(cls):
        U=get_user_model();cls.owner=U.objects.create_superuser(email='owner-r315@example.test',password='SyntheticOnlyR315!',email_verified=True)
        cls.a=U.objects.create_user(email='student-a-r315@example.test',password='SyntheticOnlyR315!',email_verified=True)
        cls.b=U.objects.create_user(email='student-b-r315@example.test',password='SyntheticOnlyR315!',email_verified=True)
        cls.c=U.objects.create_user(email='student-c-r315@example.test',password='SyntheticOnlyR315!',email_verified=True)
        cls.uni=University.objects.create(code='r315-uni',name='Synthetic university')
        d=Department.objects.create(code='r315-dept',name='Synthetic department');d2=Department.objects.create(code='r315-dept2',name='Other department')
        cls.unit=AcademicUnit.objects.create(university=cls.uni,department=d,faculty='Synthetic')
        cls.unit2=AcademicUnit.objects.create(university=cls.uni,department=d2,faculty='Synthetic')
        for u,unit in [(cls.a,cls.unit),(cls.b,cls.unit),(cls.c,cls.unit2)]:AcademicMembership.objects.create(user=u,unit=unit,verified=True,level='100')
    def setUp(self):
        community.configure(self.owner,self.uni.pk,'Synthetic region',3,True,'Reviewed cohort',0)
        self.ma=community.join(self.a,CONSENT_VERSION,CONSENT_SHA256,True)
        self.mb=community.join(self.b,CONSENT_VERSION,CONSENT_SHA256,True)
        self.mc=community.join(self.c,CONSENT_VERSION,CONSENT_SHA256,True)
    def role(self,m,role='lead',scope='campus',revision=None,actor=None):
        return community.lifecycle(actor or self.owner,m.pk,'assign',m.revision if revision is None else revision,'Reviewed appointment',role,scope)
    def complete(self,user):
        for m,(_,_,items) in MODULES.items():training.submit(user,m,digest(m),[q[2] for q in items],True)
    def issued(self):
        self.complete(self.a);return credential.issue(self.owner,self.ma.pk,self.ma.revision,'Reviewed internal training')
    def verify(self,token):return credential.public_verify(RequestFactory().get('/verify/',secure=True,REMOTE_ADDR='192.0.2.1'),token)
    def test_campus_seats_and_authority(self):
        row=self.role(self.ma);self.assertEqual(row.role,'lead');self.assertEqual(row.role_scope,'campus')
        with self.assertRaises(ValueError):self.role(self.mb)
        with self.assertRaises(PermissionError):self.role(self.mc,actor=self.a)
        with self.assertRaises(ValueError):self.role(row,revision=1)
        self.assertEqual(community.student_payload(self.a)['membership']['role'],'lead');self.assertEqual(community.student_payload(self.b)['membership']['role'],'')
    def test_department_seats_use_real_unit_and_release_on_suspension(self):
        row=self.role(self.ma,scope='department');self.role(self.mc,scope='department')
        with self.assertRaises(ValueError):self.role(self.mb,scope='department')
        suspended=community.suspend(self.owner,row.pk,'Reviewed suspension');self.assertEqual(suspended.role,'')
        self.role(self.mb,scope='department');reinstated=community.lifecycle(self.owner,row.pk,'reinstate',suspended.revision,'Reviewed return');self.assertEqual(reinstated.role,'')
    def test_changed_binding_and_alumni(self):
        row=self.role(self.ma);AcademicMembership.objects.filter(user=self.a).update(unit=self.unit2)
        self.assertEqual(community.student_payload(self.a)['membership']['role'],'')
        with self.assertRaises(ValueError):self.role(row)
        alumni=community.lifecycle(self.owner,row.pk,'alumni',row.revision,'Verified graduation review');self.assertEqual(alumni.state,'alumni')
        with self.assertRaises(ValueError):community.join(self.a,CONSENT_VERSION,CONSENT_SHA256,True)
        self.assertEqual(community.student_payload(self.a)['training'],[])
    def test_training_scored_and_idempotent(self):
        m='product';wrong=[(q[2]+1)%3 for q in MODULES[m][2]];right=[q[2] for q in MODULES[m][2]]
        row=training.submit(self.a,m,digest(m),wrong,True);self.assertIsNone(row.completed_at);self.assertEqual(row.last_score,0)
        completed=training.submit(self.a,m,digest(m),right,True);self.assertIsNotNone(completed.completed_at);self.assertEqual(completed.attempts,2)
        replay=training.submit(self.a,m,digest(m),wrong,True);self.assertEqual(replay.completed_at,completed.completed_at);self.assertEqual(replay.attempts,2);self.assertEqual(replay.last_score,3)
        self.assertEqual(Progress.objects.filter(membership=self.mb).count(),0)
        self.assertFalse(any('answer' in q for m in community.student_payload(self.a)['training'] for q in m['questions']))
    def test_training_rechecks_suspension_and_scope(self):
        m='product';right=[q[2] for q in MODULES[m][2]];community.suspend(self.owner,self.ma.pk,'Review')
        with self.assertRaises(PermissionError):training.submit(self.a,m,digest(m),right,True)
        AcademicMembership.objects.filter(user=self.b).update(verified=False)
        with self.assertRaises(PermissionError):training.submit(self.b,m,digest(m),right,True)
        self.assertFalse(Progress.objects.exists())
    def test_issue_requires_complete_verified_training_and_owner(self):
        with self.assertRaises(ValueError):credential.issue(self.owner,self.ma.pk,1,'Incomplete')
        self.complete(self.a)
        with self.assertRaises(PermissionError):credential.issue(self.a,self.ma.pk,1,'Denied')
        row=credential.issue(self.owner,self.ma.pk,1,'Reviewed');self.assertEqual(credential.issue(self.owner,self.ma.pk,1,'Replay').pk,row.pk);self.assertEqual(Credential.objects.count(),1)
        self.assertIsNone(row.public_token);self.a.refresh_from_db();self.assertIsNone(self.a.ambassador_until);self.assertFalse(AmbassadorAppointmentM12.objects.exists());self.assertFalse(AmbassadorApplicationM12.objects.exists())
    def test_public_consent_isolation_and_token_rotation(self):
        row=self.issued();self.assertEqual(credential.private_payload(self.b)['records'],[])
        with self.assertRaises(Credential.DoesNotExist):credential.share(self.b,row.pk,1,True,CONSENT_DIGEST)
        with self.assertRaises(ValueError):credential.share(self.a,row.pk,1,True,'invalid')
        row=credential.share(self.a,row.pk,1,True,CONSENT_DIGEST);old=row.public_token
        response=self.verify(old);self.assertEqual(response.status_code,200);self.assertIn(b'Valid',response.content);self.assertNotIn(self.a.email.encode(),response.content);self.assertNotIn(b'last_score',response.content)
        row=credential.share(self.a,row.pk,row.revision,False,'');self.assertEqual(self.verify(old).status_code,404)
        row=credential.share(self.a,row.pk,row.revision,True,CONSENT_DIGEST);self.assertNotEqual(row.public_token,old)
    def test_revoke_and_owner_reviewed_reissue(self):
        row=self.issued();row=credential.share(self.a,row.pk,row.revision,True,CONSENT_DIGEST);token=row.public_token
        row=credential.revoke(self.owner,row.pk,row.revision,'Correction');self.assertIn(b'Revoked',self.verify(token).content)
        with self.assertRaises(ValueError):credential.share(self.a,row.pk,row.revision,True,CONSENT_DIGEST)
        new=credential.issue(self.owner,self.ma.pk,self.ma.revision,'Reviewed correction');self.assertNotEqual(new.reference,row.reference);self.assertEqual(new.supersedes_id,row.pk);self.assertIsNone(new.public_token)
    def test_verification_rate_limit_fail_closed(self):
        with patch('accounts.community_credential_m48b.reserve_sliding',return_value=(False,'hash',15)):
            response=self.verify('a'*48);self.assertEqual(response.status_code,429);self.assertEqual(response['Retry-After'],'15')
        with patch('accounts.community_credential_m48b.reserve_sliding',side_effect=credential.ThrottleUnavailable()):self.assertEqual(self.verify('a'*48).status_code,503)

    def test_private_recognition_requires_owner_issued_current_credential(self):
        self.complete(self.a)
        self.assertEqual(credential.private_payload(self.a)['records'],[])
        row=credential.issue(self.owner,self.ma.pk,self.ma.revision,'Reviewed recognition')
        self.assertEqual(credential.private_payload(self.a)['records'][0]['recognition_badge'],'Owner-reviewed current ambassador training')
        self.assertEqual(credential.private_payload(self.b)['records'],[])
        credential.revoke(self.owner,row.pk,row.revision,'Correction')
        self.assertIsNone(credential.private_payload(self.a)['records'][0]['recognition_badge'])

    def test_professional_navigation_projects_canonical_access(self):
        from cwic.access056 import decisions
        from .community_ambassador_rules_m48a import professional_routes
        self.assertEqual(community.student_payload(self.a)['professional_routes'],professional_routes(decisions(self.a)))
        self.assertFalse(community.student_payload(self.a)['professional_routes']['gigs'])
