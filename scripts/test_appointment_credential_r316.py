"""Portable behavioral rules plus source wiring checks; no DB or model inference."""
import ast,hashlib,unittest,sys
from datetime import datetime,timedelta,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.appointment_credential_rules_m48b import appointment_snapshot,snapshot_digest,current_service,service_intervals,PUBLIC_CONSENT,CONSENT_DIGEST
from accounts.community_credential_rules_m48b import CONSENT_DIGEST as TRAINING_DIGEST
NOW=datetime(2026,12,15,tzinfo=timezone.utc)
START=NOW-timedelta(days=10);ACTIVATED=START-timedelta(days=2);EXPIRY=NOW+timedelta(days=10)
class Rules(unittest.TestCase):
    def valid(self,**changes):
        return dict(appointment_id=1,university_id=2,role='lead',accepted_at=ACTIVATED-timedelta(days=1),activated_at=ACTIVATED,policy_id=3,agreement_digest='a'*64,**{})|changes
    def test_snapshot_requires_authorized_record_and_immutable_identity(self):
        base=appointment_snapshot(**self.valid());d=snapshot_digest(base)
        self.assertEqual(len(d),64);self.assertEqual(snapshot_digest(dict(reversed(list(base.items())))),d)
        for change in ({'role':'media'},{'appointment_id':2},{'university_id':3},{'policy_id':4},{'agreement_digest':'b'*64}):self.assertNotEqual(snapshot_digest(appointment_snapshot(**self.valid(**change))),d)
        for change in ({'role':'fake'},{'policy_id':None},{'policy_id':True},{'accepted_at':None},{'accepted_at':NOW},{'activated_at':ACTIVATED.replace(tzinfo=None)},{'agreement_digest':'x'*64}):
            with self.subTest(change=change),self.assertRaises(ValueError):appointment_snapshot(**self.valid(**change))
    def test_only_active_current_single_observed_period(self):
        good=dict(state='active',eligible=True,activated_at=ACTIVATED,service_until=EXPIRY,periods=[(START,EXPIRY)],now=NOW)
        self.assertTrue(current_service(**good))
        for change in ({'state':'invited'},{'state':'suspended'},{'state':'ended'},{'eligible':False},{'eligible':1},{'service_until':NOW},{'periods':[]},{'periods':[(START,EXPIRY),(START,EXPIRY)]},{'periods':[(START,EXPIRY+timedelta(days=1))]},{'periods':[(NOW+timedelta(seconds=1),EXPIRY)]}):
            with self.subTest(change=change):self.assertFalse(current_service(**(good|change)))
    def test_recorded_service_excludes_unelapsed_and_unobserved_time(self):
        old_start=START-timedelta(days=10);old_expiry=START-timedelta(days=1);old_closed=old_start+timedelta(days=3)
        periods=[(START,EXPIRY,None),(old_start,old_expiry,old_closed)]
        evidence,seconds=service_intervals(periods,NOW)
        self.assertEqual(seconds,13*86400);self.assertEqual(evidence[-1]['end'],NOW.isoformat());self.assertEqual(evidence[0]['end'],old_closed.isoformat())
        _,seconds=service_intervals([(START,NOW-timedelta(days=2),None)],NOW);self.assertEqual(seconds,8*86400)
    def test_reject_invalid_overlap_future_and_unbounded_history(self):
        for periods in [[(START,EXPIRY,None),(START,EXPIRY,None)],[(NOW+timedelta(days=1),EXPIRY,None)],[(START,START,None)],[(START,EXPIRY,EXPIRY+timedelta(days=1))],[(START,EXPIRY,None)]*101,[(START.replace(tzinfo=None),EXPIRY,None)]]:
            with self.subTest(periods=len(periods)),self.assertRaises(ValueError):service_intervals(periods,NOW)
    def test_appointment_consent_not_training_consent(self):
        self.assertEqual(CONSENT_DIGEST,hashlib.sha256(PUBLIC_CONSENT.encode()).hexdigest());self.assertNotEqual(CONSENT_DIGEST,TRAINING_DIGEST)
        for text in ('role','activation','Your name, email, earnings, agreement and service history are not published'):self.assertIn(text,PUBLIC_CONSENT)
class Wiring(unittest.TestCase):
    def read(self,p):return (ROOT/p).read_text()
    def test_existing_credential_registry_subject_constraint_and_migration(self):
        model=self.read('backend/accounts/models.py');migration=self.read('backend/accounts/migrations/0081_appointment_credential.py');ast.parse(model);ast.parse(migration)
        for token in ('m48b_one_current_appointment_credential','m48b_exact_credential_subject','appointment_snapshot','appointment__isnull=False','membership__isnull=False'):self.assertIn(token,model);self.assertIn(token,migration)
        self.assertNotIn('CreateModel',migration);self.assertNotIn('RunPython',migration);self.assertNotIn('RemoveField',migration)
    def test_locked_issuance_and_nonfinancial_read_only_appointment_boundary(self):
        s=self.read('backend/accounts/appointment_credential_m48b.py');tree=ast.parse(s)
        self.assertIn('community.owner(actor,lock=True)',s);self.assertIn('StudentUser.objects.select_for_update()',s);self.assertIn('Appointment.objects.select_for_update()',s);self.assertIn('expected_digest!=digest or not active(row)',s)
        self.assertIn('Credential.objects.create(appointment=row',s);self.assertIn('raise ValueError(\'Revoke the outdated record before reissue\')',s)
        for name in ('Appointment','Period','StudentUser'):
            for call in (x for x in ast.walk(tree) if isinstance(x,ast.Call)):
                text=ast.get_source_segment(s,call)
                self.assertFalse(text.startswith(name+'.objects') and any(t in text for t in ('.create(','.update(','.delete(','.save(')),text)
        for forbidden in ('RewardLedger','ambassador_until','Subscription.objects','settlement','payment.objects'):self.assertNotIn(forbidden,s)
    def test_same_privacy_share_and_verification_path(self):
        s=self.read('backend/accounts/community_credential_m48b.py');self.assertIn('Q(membership__user=user)|Q(appointment__user=user)',s);self.assertIn('Credential.objects.select_for_update().get(pk=owned_id)',s);self.assertIn("appointment.status(row)!='valid'",s);self.assertIn('consent_sha256!=appointment.CONSENT_DIGEST',s);self.assertIn('reserve_sliding(',s);self.assertIn('public_consent_at__isnull=False',s)
        self.assertIn("'review_required':'Review required'",s);self.assertIn('row.appointment_snapshot.get(\'role\')',s);self.assertNotIn('row.appointment_snapshot.get(\'agreement_digest\')',s)
    def test_existing_web_and_native_routes_export_and_explicit_consent(self):
        v=self.read('backend/accounts/business_views_m09.py');web=self.read('backend/accounts/templates/accounts/ambassador_m12.html');owner=self.read('backend/accounts/templates/accounts/business_m09.html');mobile=self.read('mobile/lib/screens/ambassador_m16_screen.dart')
        self.assertIn('financial_write(issue_appointment',v);self.assertIn('appointment_credential_issue',owner);self.assertIn('expected_digest',owner);self.assertIn('request.GET.get(\'download\')==\'service\'',v);self.assertIn('Content-Disposition',v);self.assertIn('private, no-store',v);self.assertIn('download=service',web);self.assertIn('appointment_credentials',web);self.assertIn('appointment_credentials',mobile);self.assertIn('shareCredential(record,appointmentRecords,true)',mobile);self.assertIn('if(ok==true&&mounted&&allowed)',mobile);self.assertIn('Clipboard.setData',mobile)
if __name__=='__main__':unittest.main()
