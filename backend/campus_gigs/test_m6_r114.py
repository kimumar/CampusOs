from django.test import TestCase
from .models import JobSource,JobOpportunity,CareerCategory
from .models036 import JobVerification036
from .views import catalogue_counts

class M6Catalogue(TestCase):
    def test_distinct_counts_and_missing_evidence(self):
        source=JobSource.objects.create(name='Synthetic official',base_url='https://example.test',access_method='official')
        partner=JobSource.objects.create(name='Synthetic partner',base_url='https://example.test/partner',access_method='partner')
        categories=[CareerCategory.objects.create(slug=f'fixture-{i}',name=f'Fixture {i}') for i in range(2)]
        for i,(src,evidence) in enumerate(((source,True),(partner,True),(source,False),(source,None))):
            j=JobOpportunity.objects.create(source=src,external_job_id=str(i),title='Synthetic',employer='Fixture',arrangement='remote',application_url='https://example.test/'+str(i),active=True)
            j.categories.add(*categories)
            if evidence is not None:JobVerification036.objects.create(job=j,canonical_hash=str(i)*64,fingerprint=str(i)*64,evidence={'http_verified':evidence})
        qs=JobOpportunity.objects.filter(categories__slug__startswith='fixture-')
        old=qs.distinct();verified=old.filter(verification036__evidence__http_verified=True)
        expected=(old.count(),verified.exclude(source__access_method__in=['partner']).count(),verified.filter(source__access_method__in=['partner']).count())
        with self.assertNumQueries(1):actual=catalogue_counts(qs,['partner'])
        self.assertEqual(actual,expected);self.assertEqual(actual,(4,1,1))
