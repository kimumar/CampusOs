"""Native isolated ORM acceptance for context; model execution is forbidden."""
import uuid
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from cwic.chat_service_r161 import turn
from cwic.ai_quota_m25b import core_status,QuotaReplay
from cwic.assistant_contract_r136 import Authority

class ContextLogicalNative(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user(email='m32a-a@example.test',email_verified=True)
        self.other=get_user_model().objects.create_user(email='m32a-b@example.test',email_verified=True)
    def ask(self,user,q,prior,key=None):
        return turn(user,{'action':'ask','question':q,'previous':prior},lambda:True,lambda:False,request_id=key or str(uuid.uuid4()))
    def test_followup_rechecks_authority_and_charges_only_account(self):
        authority=lambda u:Authority(str(u.pk),str(u.browser_security_epoch),frozenset({'guidance','courses'} if u.pk==self.user.pk else {'guidance'}))
        with patch('cwic.chat_service_r161.owner',side_effect=lambda u:u),patch('cwic.chat_service_r161.authority',side_effect=authority),patch('cwic.chat_service_r161.deterministic',return_value={'kind':'academic_records','feature':'courses','records':[{'payload':{'code':'ENG101','title':'Fixture','units':3}}]}) as read,patch('cwic.academic_assistant_views_r90.run_paid') as inference:
            r=self.ask(self.user,'my courses',None);key=str(uuid.uuid4());self.assertEqual(r['intent'],'courses')
            self.assertIn('ENG101',self.ask(self.user,'show them again',r['intent'],key)['answer'])
            with self.assertRaises(QuotaReplay):self.ask(self.user,'show them again',r['intent'],key)
            self.assertIsNone(self.ask(self.other,'show them again','courses')['intent']);self.assertEqual(read.call_count,2)
            self.assertEqual(core_status(self.user)['used'],2);self.assertEqual(core_status(self.other)['used'],1);inference.assert_not_called()
    def test_ambiguous_and_mixed_context_no_private_read(self):
        with patch('cwic.chat_service_r161.owner',side_effect=lambda u:u),patch('cwic.chat_service_r161.deterministic') as read,patch('cwic.academic_assistant_views_r90.run_paid') as inference:
            for q in ('yes','explain that','explain gravity and show my courses','show my friend’s courses'):
                r=self.ask(self.user,q,'courses');self.assertIsNone(r['intent']);self.assertFalse(r['generated'])
            read.assert_not_called();inference.assert_not_called();self.assertEqual(core_status(self.user)['used'],4)
