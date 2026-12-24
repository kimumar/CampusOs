import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(p):return (ROOT/p).read_text(encoding='utf-8')
class SponsorshipContract(unittest.TestCase):
    def test_owner_mfa_and_funding(self):
        s=read('backend/accounts/sponsorship_m05.py')
        for x in ('request.is_secure()', 'verified(request,OwnerMFA', 'require_enabled(actor)', 'source_evidence(evidence)', 'unmatched(BankStatementLine', 'funding_lines(', 'BankMovement055m.objects.create', 'transaction.atomic'):
            self.assertIn(x,s)
        self.assertIn('CW_SPONSORSHIP_ENABLED","0"',read('backend/config/settings.py'))
    def test_no_paid_or_referral_writes(self):
        s=read('backend/accounts/sponsorship_m05.py');self.assertIn("user.save(update_fields=['sponsored_until'])",s);self.assertNotIn('SubscriptionPayment.objects.create',s);self.assertNotIn('StudentCommissionM01.objects.create',s)
    def test_migration_and_routes(self):
        self.assertIn('0032_m05_sponsorship',read('scripts/rehearse_m01_migration.py'))
        self.assertIn('cw_owner_sponsorship_m05',read('backend/config/urls.py'));self.assertIn('cw_owner_sponsorship_m05',read('backend/accounts/owner_navigation056.py'))
    def test_student_guidance(self):
        self.assertIn("case 'sponsored'",read('mobile/lib/services/subscription055i.dart'));screen=read('mobile/lib/screens/subscription055i_screen.dart');self.assertIn("state == 'sponsored'",screen);self.assertIn('Your Plus access is funded by a sponsor. No payment is required during the funded period.',screen);self.assertIn('Free access and your records remain available.',screen);self.assertNotIn('FeatureHelpM01',screen)
