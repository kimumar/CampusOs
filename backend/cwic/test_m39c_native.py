"""Staged native shared chat service checks; synthetic provider only."""
from unittest.mock import patch
from contextlib import ExitStack
from uuid import uuid4
from django.test import SimpleTestCase
from types import SimpleNamespace
from cwic.chat_service_r161 import turn

class ResearchChatNative(SimpleTestCase):
    def test_public_research_admission_and_revocation(self):
        u=SimpleNamespace(pk='test-student')
        ask={'action':'ask','question':'research public sources: solar energy','previous':None}
        with ExitStack() as stack:
            def mock(name,**kw):return stack.enter_context(patch(name,**kw))
            mock('cwic.chat_service_r161.owner',return_value=u)
            mock('cwic.chat_service_r161.authority',return_value='test-authority')
            tier=mock('cwic.access056.decisions',return_value={'paid_access':False})
            mock('cwic.feature_gateway_r158.generation_owner',return_value=u)
            usage=mock('cwic.chat_service_r161.reserve',return_value={'remaining':10})
            enabled=mock('cwic.academic_research_m39c.enabled',return_value=True)
            research=mock('cwic.academic_research_m39c.research',return_value='Verified synthetic public record')
            def send(payload,auth=lambda:True):return turn(u,payload,auth,lambda:False,request_id=str(uuid4()))
            self.assertIn('Plus',send({**ask,'research_consent':True})['answer']);research.assert_not_called()
            tier.return_value={'paid_access':True}
            self.assertIn('separate consent',send({**ask,'consent':True})['answer']);research.assert_not_called()
            enabled.return_value=False
            self.assertIn('not enabled',send({**ask,'research_consent':True})['answer']);research.assert_not_called()
            enabled.return_value=True
            r=send({**ask,'research_consent':True});self.assertFalse(r['generated']);self.assertEqual(r['answer'],'Verified synthetic public record')
            self.assertEqual(research.call_args.args[0],('discover','solar energy',''))
            self.assertTrue(usage.call_args.kwargs.get('request_id'))
            with self.assertRaises(ValueError):send({**ask,'research_consent':True,'excerpt':'private text'})
            research.side_effect=lambda *a,**k:(tier.configure_mock(return_value={'paid_access':False}),k['check']())[1]
            with self.assertRaises(PermissionError):send({**ask,'research_consent':True})
