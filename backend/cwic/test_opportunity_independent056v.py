from django.test import TestCase, override_settings
from django.urls import resolve, Resolver404
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta
from cwic.access056 import allowed

@override_settings(CWIC_CANDIDATE_ENABLED=False, CW_OPPORTUNITIES_ENABLED=True, CW_TRUST_ENABLED=False)
class IndependentOpportunities056V(TestCase):
    def test_routes(self):
        for path in ('opportunities/', 'opportunities/applications/', 'opportunities/1/match/', 'opportunities/recommendations/'):
            self.assertTrue(resolve('/'+path, urlconf='cwic.opportunity_urls056'))
        for path in ('/connect/', '/circles/', '/privacy/requests/'):
            with self.assertRaises(Resolver404): resolve(path, urlconf='cwic.opportunity_urls056')
    def test_paid_only(self):
        User=get_user_model()
        paid=User.objects.create_user(email='paid056v@example.test', password='Synthetic056V!', email_verified=True, paid_until=timezone.now()+timedelta(days=2))
        trial=User.objects.create_user(email='trial056v@example.test', password='Synthetic056V!', email_verified=True, trial_started_at=timezone.now())
        courtesy=User.objects.create_user(email='life056v@example.test', password='Synthetic056V!', email_verified=True, complimentary_lifetime=True)
        self.assertTrue(allowed(paid,'opportunities'))
        self.assertFalse(allowed(trial,'opportunities'))
        self.assertTrue(allowed(courtesy,'opportunities'))
        from cwic.models import FeatureSwitch
        FeatureSwitch.objects.create(feature='opportunities', enabled=False, changed_by=paid)
        self.assertFalse(allowed(paid,'opportunities'))
