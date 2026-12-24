from datetime import timedelta
import json
from unittest.mock import patch
from django.test import TestCase
from django.utils import timezone
from .publisher_directory056 import refresh,available_grants
from .publisher_directory_rules056 import MANIFEST_PATH
from .models import CareerPublisherDirectory056


class PublisherDirectoryIntegration056(TestCase):
    def test_directory_removal_revokes_both_domains(self):
        url='https://directory.example/publishers.json'
        host='publisher.example'; manifest='https://'+host+MANIFEST_PATH
        publisher='Synthetic Publisher'
        identity={'publisher':publisher,'host':host,'manifest_url':manifest}
        now=timezone.now()
        base=dict(publisher=publisher,host=host,permission_url=manifest,basis='Synthetic explicit permission to retrieve and redistribute listings.',expires_at=(now+timedelta(days=20)).isoformat())
        grants=[base|dict(domain='opportunities',path_prefix='/awards/',seeds=[{'url':'https://'+host+'/awards/feed','format':'json'}]),base|dict(domain='recruitment',path_prefix='/',seeds=[{'url':'https://'+host+'/jobs.json','format':'json'}])]
        def body(value):return json.dumps(value).encode()
        responses={url:body({'schema':1,'publishers':[identity]}),manifest:body(dict(schema=1,publisher=publisher,automated_retrieval=True,listing_redistribution=True,grants=grants))}
        with patch.dict('os.environ',{'CW_CAREER_TRUSTED_DIRECTORIES':json.dumps([url]),'CW_CAREER_PUBLISHER_GRANTS':''}),patch('cwic.publisher_directory056.read_public',side_effect=lambda u:responses[u]):
            self.assertEqual(refresh()['approved_declarations'],2)
            self.assertEqual({g['domain'] for g in available_grants(timezone.now())},{'recruitment','opportunities'})
            responses[url]=body({'schema':1,'publishers':[]})
            self.assertEqual(refresh()['approved_declarations'],0)
            self.assertEqual(available_grants(timezone.now()),[])
        self.assertEqual(CareerPublisherDirectory056.objects.count(),1)
