"""Executable policy rules and source integration boundaries; ORM tests are separate."""
import ast, hashlib, sys, unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'backend'))
from accounts.community_ambassador_rules_m48a import *
class CommunityRules(unittest.TestCase):
 def test_valid_owner_cohort(self):self.assertEqual(validate_cohort(' Lagos ',100,False,' open later '),('Lagos',100,False,'open later'))
 def test_invalid_cohort(self):
  for args in [('',10,True,'x'),('r',0,True,'x'),('r',10001,True,'x'),('r',True,True,'x'),('r',10,1,'x'),('r',10,False,'')]:
   with self.subTest(args=args),self.assertRaises(ValueError):validate_cohort(*args)
 def test_exact_consent(self):
  self.assertEqual(hashlib.sha256(CONSENT_TEXT.encode()).hexdigest(),CONSENT_SHA256);validate_consent(CONSENT_VERSION,CONSENT_SHA256,True)
  for v,d,a in [('old',CONSENT_SHA256,True),(CONSENT_VERSION,'0'*64,True),(CONSENT_VERSION,CONSENT_SHA256,False),(CONSENT_VERSION,CONSENT_SHA256,1)]:
   with self.assertRaises(ValueError):validate_consent(v,d,a)
 def test_join_idempotence_and_capacity(self):
  self.assertEqual(membership_action(same_institution=True,enabled=True,state=None,count=0,capacity=1),'join')
  self.assertEqual(membership_action(same_institution=True,enabled=True,state='active',count=1,capacity=1),'existing')
  with self.assertRaises(ValueError):membership_action(same_institution=True,enabled=True,state=None,count=1,capacity=1)
 def test_ineligible_or_suspended(self):
  for s,e,st in [(False,True,None),(True,False,None),(True,True,'suspended'),(True,True,'ended')]:
   with self.assertRaises(ValueError):membership_action(same_institution=s,enabled=e,state=st,count=0,capacity=1)
 def test_no_financial_or_appointment_writes_in_membership_service(self):
  text=(R/'backend/accounts/community_ambassador_m48a.py').read_text();ast.parse(text)
  for prohibited in ['ambassador_until','RewardLedger','AmbassadorAppointment','settlement','subscription','commission','payment']:
   self.assertNotIn(prohibited,text)
  self.assertIn('select_for_update()',text);self.assertIn("user=user,state__in=OPEN",text)
 def test_distinct_consumer_and_schema(self):
  paths=['backend/accounts/models.py','backend/accounts/business_views_m09.py','backend/accounts/urls.py','backend/accounts/migrations/0078_community_ambassador_m48a.py']
  for path in paths:ast.parse((R/path).read_text(),path)
  s=(R/'backend/accounts/business_views_m09.py').read_text();self.assertIn('financial_write(community.configure',s);self.assertIn("set(request.data)=={'action','consent_version','consent_sha256','accepted'}",s)
  self.assertIn("growth/community-ambassadors/",(R/'backend/accounts/urls.py').read_text());self.assertIn('communityAmbassadorM48A',(R/'mobile/lib/services/auth_api.dart').read_text());self.assertIn('CommunityAmbassadorM48AScreen',(R/'mobile/lib/screens/profile_screen.dart').read_text());self.assertIn('community.consent.sha256',(R/'backend/accounts/templates/accounts/ambassador_m12.html').read_text())
if __name__=='__main__':unittest.main()
