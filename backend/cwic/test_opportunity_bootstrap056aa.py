from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase
from cwic.opportunity_bootstrap056aa import REVIEWED,bootstrap,RECORDS,MARKER
from cwic.models import Opportunity,OpportunityPublisherGrant056Y,OpportunitySource
from cwic.career_visibility056 import visible,funding_data
class BootstrapTests(TestCase):
    @patch.dict('os.environ',{'CW_CAREER_PUBLISHER_GRANTS':'','CW_CAREER_TRUSTED_DIRECTORIES':'','CW_OPPORTUNITY_AUTO_PUBLISH':'1'})
    def test_seed_idempotence_and_expiry(self):
        result=bootstrap(REVIEWED)
        self.assertEqual(result['editorial_created'],4)
        self.assertEqual(result['publisher_grants_created'],1)
        self.assertEqual(result['seed_sources_created'],3)
        self.assertEqual(visible(REVIEWED).filter(evidence__startswith=MARKER).count(),4)
        self.assertEqual(bootstrap(REVIEWED)['editorial_created'],0)
        first=Opportunity.objects.get(source_url=RECORDS[0][1]); first.published=False;first.save(update_fields=['published'])
        bootstrap(REVIEWED)
        first.refresh_from_db();self.assertFalse(first.published)
        self.assertEqual(visible(REVIEWED+timedelta(days=8)).filter(evidence__startswith=MARKER).count(),0)
        self.assertEqual(funding_data(Opportunity.objects.get(source_url=RECORDS[1][1]),REVIEWED)['funding_status'],'partially_funded')
        self.assertIsNone(OpportunityPublisherGrant056Y.objects.get().reviewed_by_id)
        grant=OpportunityPublisherGrant056Y.objects.get();grant.active=False;grant.save(update_fields=['active']);bootstrap(REVIEWED);grant.refresh_from_db();self.assertFalse(grant.active)
    @patch.dict('os.environ',{'CW_CAREER_PUBLISHER_GRANTS':'','CW_CAREER_TRUSTED_DIRECTORIES':'','CW_OPPORTUNITY_AUTO_PUBLISH':'0'})
    def test_publication_pause(self):
        self.assertEqual(bootstrap(REVIEWED)['editorial_created'],0)
        self.assertFalse(Opportunity.objects.filter(evidence__startswith=MARKER).exists())
