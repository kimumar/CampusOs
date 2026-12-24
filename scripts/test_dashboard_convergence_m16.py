import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class DashboardConvergenceM16Tests(unittest.TestCase):
    def test_single_account_snapshot_contains_all_required_surfaces(self):
        source=(ROOT/'backend/accounts/dashboard_sync_m16.py').read_text()
        for section in ("'referrals'", "'withdrawals'", "'subscription'", "'entitlements'", "'dashboard_contract'", "'snapshot_sha256'"):
            self.assertIn(section,source)
        self.assertIn('def account_snapshot(',source)
        self.assertIn('def account_dashboard_api(',source)

    def test_api_route_and_mobile_surfaces_share_one_service(self):
        urls=(ROOT/'backend/accounts/urls.py').read_text()
        auth=(ROOT/'mobile/lib/services/auth_api.dart').read_text()
        service=(ROOT/'mobile/lib/services/dashboard_sync_m16.dart').read_text()
        profile=(ROOT/'mobile/lib/screens/profile_screen.dart').read_text()
        subscription=(ROOT/'mobile/lib/screens/subscription055i_screen.dart').read_text()
        ambassador=(ROOT/'mobile/lib/screens/ambassador_m16_screen.dart').read_text()
        self.assertIn('commerce/dashboard/',urls)
        self.assertIn('accountDashboardM16',auth)
        # A profile visit must fetch the current financial policy, not a cached snapshot.
        self.assertIn('DashboardSyncM16.load(force: true)',profile)
        self.assertIn('DashboardSyncM16.load(force: force)',subscription)
        self.assertIn('DashboardSyncM16.adopt',ambassador)
        self.assertIn('snapshotIsFresh',service)

    def test_owner_snapshot_reports_referral_and_entitlement_convergence(self):
        source=(ROOT/'backend/accounts/dashboard_sync_m16.py').read_text()
        template=(ROOT/'backend/accounts/templates/accounts/dashboard_sync_m16.html').read_text()
        for field in ('student_attributions','active_paid_until_accounts','active_google_paid_accounts','active_sponsored_accounts'):
            self.assertIn(field,source)
            self.assertIn(field,template)

if __name__=='__main__':unittest.main()
