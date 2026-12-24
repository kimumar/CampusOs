import ast
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
A=ROOT/'backend/accounts'
def source(name):return (A/name).read_text(encoding='utf-8-sig')

class M09ClosureR32(unittest.TestCase):
    def test_prospective_display_authority(self):
        for name in ('subscription055i.py','web_portal.py','owner_dashboard.py','owner_analytics056.py','dashboard_sync_m16.py'):
            self.assertIn('prospective_display(',source(name),name)
        for name in ('policy_runtime_m09.py','google_billing_m01.py','subscription055i.py','web_portal.py'):
            self.assertIn('policy_snapshot=',source(name),name)
        self.assertIn('subscription["monthly_price_ngn"]',source('views.py'))
    def test_legacy_mutation_boundary(self):
        self.assertIn('publish_owner_configuration(actor,target',source('subscription055i.py'))
        self.assertIn('Subscription pricing is read-only',source('subscription055i.py'))
        cls=next(n for n in ast.parse(source('admin.py')).body if isinstance(n,ast.ClassDef) and n.name=='CampusBusinessSettingsAdmin')
        fields=next(ast.literal_eval(n.value) for n in cls.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='readonly_fields' for t in n.targets))
        self.assertTrue({'monthly_price_ngn','monthly_intro_price_ngn','trial_days','offline_hours','monthly_sales_enabled','quarterly_sales_enabled'}<=set(fields))
    def test_publication_and_worker_verify_actual_inputs(self):
        # R46 permits only the dedicated price-only publication to hold sales
        # while the exact provider catalogue readback is pending. All other
        # consumers remain subject to effective-state verification.
        tree=ast.parse(source('business_m09.py'))
        publish=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='publish_owner_configuration')
        calls=[n for n in ast.walk(publish) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='verify_publication']
        self.assertEqual(len(calls),1)
        self.assertEqual(ast.unparse(calls[0]),'verify_publication(row, allow_pending_price=_price_only)')
        self.assertIn('verify_price_change(actor,p,config,business)',source('business_m09.py'))
        runtime=source('policy_runtime_m09.py')
        self.assertIn('def verify_publication(policy,*,allow_pending_price=False)',runtime)
        self.assertIn('pending_price=pending_hold(policy,rows,local)',runtime)
        self.assertIn("name=='subscriptions' and pending_price",runtime)
        self.assertIn("if bad:raise ValueError('Effective consumer verification failed:",runtime)
        self.assertIn("if local.monthly_sales_enabled:raise ValueError('Unconfirmed price revision must hold new sales')",source('google_shared_pricing_r46.py'))
        self.assertIn('actual=effective_consumer_status()',source('policy_runtime_m09.py'))
        self.assertIn('audit_effective()',source('management/commands/cw_business_policy_sync_m09.py'))
        self.assertIn('audit_business_policy()', (ROOT/'backend/cwic/autopilot052.py').read_text())
        self.assertIn('owner_terms_at(attribution.created_at)',source('personal_policy_m13.py'))
    def test_frozen_legal_body_and_fresh_client_reads(self):
        legal=(ROOT/'backend/cwic/collaboration.py').read_text()
        self.assertIn("disclosure(r['key'],quote=quote)",legal)
        self.assertEqual(legal.count('quote=pricing_disclosure()'),1)
        self.assertIn("'body':r.body",source('legal_acceptance_m11_r35.py'))
        self.assertIn('DashboardSyncM16.load(force: true)',(ROOT/'mobile/lib/screens/profile_screen.dart').read_text())
        subscription=(ROOT/'mobile/lib/screens/subscription055i_screen.dart').read_text()
        self.assertIn('_policyRefresh.start();',subscription)
        self.assertIn('await refresh();',subscription)
        self.assertIn('_policyRefresh.isVerified',subscription)
        self.assertIn('DashboardSyncM16.load(force: force)',subscription)

    def test_remaining_provider_and_capacity_boundaries(self):
        self.assertIn("expected_amount=policy['monthly_price_kobo']",source('commerce_m01.py'))
        self.assertIn('policy_now!=policy',source('commerce_m01.py'))
        self.assertIn('expected_amount=prospective_plan_amount()',source('provider_recovery_m01.py'))
        self.assertIn("count()>=p['reserve_positions']",source('recruitment_m12.py'))
        self.assertIn("count()>=p['founding_positions']",source('recruitment_m12.py'))
        self.assertIn("if not per_uni or",source('ambassador_roster_m12.py'))
        self.assertIn("policy={'intro_enabled':quote['intro_enabled']}",source('management/commands/send_subscription_reminders.py'))
