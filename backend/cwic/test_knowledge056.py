from datetime import timedelta
import json,os
from unittest.mock import patch
from django.test import TestCase
from django.utils import timezone
from .knowledge056 import refresh,current
from .models import KnowledgeSnapshot056

class KnowledgeIntegration(TestCase):
    def test_refresh_revocation_and_expiry(self):
        now=timezone.now()
        config=[dict(publisher='Synthetic publisher',feed='https://example.test/feed',permission_url='https://example.test/permission',permission_until=(now+timedelta(days=1)).isoformat(),kind='json',redistribute_short_text=True)]
        data=json.dumps({'insights':[dict(title='Synthetic report',body='A sample factual statement.',source_url='https://example.test/statement',published_at=(now-timedelta(hours=1)).isoformat())]}).encode()
        with patch.dict(os.environ,{'CW_KNOWLEDGE_FEEDS':json.dumps(config)}),patch('cwic.knowledge056.retrieve',return_value=data):
            self.assertEqual(refresh()['accepted'],1);self.assertEqual(len(current(timezone.now())),1)
            self.assertLessEqual(__import__('datetime').datetime.fromisoformat(current(timezone.now())[0]['expires_at']),now+timedelta(hours=6,seconds=5))
            with patch.dict(os.environ,{'CW_KNOWLEDGE_FEEDS':''}):self.assertEqual(current(timezone.now()),[])
            KnowledgeSnapshot056.objects.update(checked_at=now-timedelta(hours=7));self.assertEqual(current(timezone.now()),[])
