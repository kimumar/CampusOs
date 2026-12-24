"""Fail on unclassified direct legacy accrual and withdrawal policy call sites.
This is a static inventory, not a substitute for ORM or provider acceptance.
"""
import ast
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]

class M09ConsumerContract(unittest.TestCase):
    def test_legacy_formula_callers_are_explicit(self):
        expected={'reward_kobo':{'accounts/commerce_m01.py','accounts/google_settlement_m01.py','accounts/personal_policy_m13.py'},'capped_reward':{'accounts/subscription_service.py'},'extended_reward':{'accounts/reward_policy050.py'},'register_referral':{'accounts/views.py','accounts/web_portal.py','cwic/trust052.py'}}
        observed={k:set() for k in expected}
        for path in (ROOT/'backend').rglob('*.py'):
            if 'migrations' in path.parts or path.name.startswith('test_'):continue
            tree=ast.parse(path.read_text(encoding='utf-8-sig'))
            for node in ast.walk(tree):
                if isinstance(node,ast.Call):
                    name=node.func.id if isinstance(node.func,ast.Name) else node.func.attr if isinstance(node.func,ast.Attribute) else None
                    if name in observed:observed[name].add(path.relative_to(ROOT/'backend').as_posix())
        self.assertEqual(observed,expected)
        for filename in ('commerce_m01.py','google_settlement_m01.py'):
            text=(ROOT/'backend/accounts'/filename).read_text()
            self.assertLess(text.index('if not legacy_student_reward_allowed(attribution)'),text.index('amount=reward_kobo('))
    def test_publication_worker_and_legal_consumer_connections(self):
        worker=(ROOT/'backend/cwic/autopilot052.py').read_text()
        self.assertIn("'activation':apply_due_business_policy()",worker)
        self.assertIn('sync_pending', (ROOT/'backend/accounts/management/commands/cw_business_policy_sync_m09.py').read_text())
        self.assertIn('quote=pricing_disclosure()', (ROOT/'backend/accounts/management/commands/send_subscription_reminders.py').read_text())
        self.assertIn('current_price_disclosure', (ROOT/'backend/cwic/collaboration.py').read_text())
        self.assertIn('current_price_disclosure', (ROOT/'mobile/lib/screens/campus_network050.dart').read_text())
