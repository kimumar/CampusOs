"""Provider usage readback with mocked HTTP; no real provider call."""
import io,json
from contextlib import contextmanager
from unittest.mock import patch
from django.test import TransactionTestCase
from .models import StudentUser,ProviderObservationR96
from .infra_budget_r96 import observe_budget,observe_provider
from .provider_credit_r94 import change_allowance
from .infra_readback_r119 import refresh_tavily
class ReadbackR119(TransactionTestCase):
    def test_once_per_day_and_cannot_renew_or_increase(self):
        owner=StudentUser.objects.create_superuser(email='r119-owner@example.test',password='test-only-password')
        observe_budget(owner,actual=0,committed=0,reserved=0,projected=0,evidence='synthetic invoice evidence')
        row=change_allowance(owner,provider='tavily',action='approve',daily=4,monthly=20,evidence='synthetic free allowance',confirmed=True)
        observe_provider(owner,provider='tavily',remaining=20,hard_cap=True,evidence='synthetic hard cap')
        observed=list(ProviderObservationR96.objects.values())
        response={'key':{'usage':10,'limit':12},'account':{'plan_usage':10,'plan_limit':12,'paygo_usage':0,'paygo_limit':0}}
        @contextmanager
        def admission(*args,**kwargs):yield lambda:None
        with patch.dict('os.environ',{'CW_TAVILY_USAGE_READBACK_APPROVED':'1','TAVILY_API_KEY':'synthetic-only'}),patch('cwic.source_admission_r97.source_admission',admission),patch('accounts.infra_readback_r119.build_opener') as opener:
            opener.return_value.open.return_value=io.BytesIO(json.dumps(response).encode())
            self.assertEqual(refresh_tavily()['state'],'observed')
            self.assertEqual(refresh_tavily()['state'],'already_attempted')
            self.assertEqual(opener.return_value.open.call_count,1)
        row.refresh_from_db();self.assertEqual(row.consumed,1);self.assertEqual(row.monthly_limit,2)
        self.assertEqual(list(ProviderObservationR96.objects.values()),observed)
