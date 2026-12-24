"""Portable contract checks. Native behavior is covered by separate ORM/widget tests."""
import ast
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
A=ROOT/'backend/accounts'
def text(path):return (ROOT/path).read_text(encoding='utf-8-sig')
def fn(path,name):
    tree=ast.parse(text(path));return next(n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
def calls(path,name):
    return {n.func.id if isinstance(n.func,ast.Name) else n.func.attr for n in ast.walk(fn(path,name)) if isinstance(n,ast.Call) and isinstance(n.func,(ast.Name,ast.Attribute))}
class R33Contract(unittest.TestCase):
    def test_new_execution_boundaries(self):
        for name,guard in [('request_withdrawal','assert_minimum_current')]:self.assertIn(guard,calls('backend/accounts/withdrawals_m01.py',name))
        for name in ('accrue_campus_evidence','accrue_achievement_evidence','allocate_withdrawal_sources','prepare_profit_close'):
            self.assertIn('assert_programme_current',calls('backend/accounts/financial_core_m14.py',name),name)
        self.assertIn('assert_ordinary_binding_current',calls('backend/accounts/referral_binding_m13.py','register_referral'))
        self.assertIn('revision',calls('backend/accounts/business_m09.py','submit_lead'))
    def test_read_only_revision_and_snapshots(self):
        src=text('backend/accounts/policy_invalidation_m09_r33.py')
        for token in ('salted_hmac','@never_cache','IsAuthenticated','verified_student','minimum_kobo','readback_sha256'):self.assertIn(token,src)
        self.assertFalse({'save','create','update','delete','get_or_create'} & calls('backend/accounts/policy_invalidation_m09_r33.py','revision'))
        self.assertIn('PolicySnapshotChanged',text('backend/accounts/dashboard_sync_m16.py'))
    def test_template_coverage(self):
        for name in ('business_m09','ambassador_m12','commerce_live_m01','commerce_owner_m01','commerce_test_m01','withdrawals_owner_m01','dashboard_sync_m16','owner_dashboard','owner_domain056','legal_document056','sponsorship_m05','owner_r12','campus_join','cw_landing034','cw_welcome034'):
            self.assertIn('policy_refresh_m09_r33.html',text(f'backend/accounts/templates/accounts/{name}.html'),name)
        self.assertIn('policy_refresh_m09_r33.html',text('backend/cwic/templates/cwic/finance053.html'))
        self.assertIn('name="policy_revision"',text('backend/accounts/templates/accounts/ambassador_m12.html'))
    def test_mobile_lifecycle_and_no_mutation_replay(self):
        for name in ('profile_screen','subscription055i_screen','ambassador_m16_screen','restricted_campus_home','campus_network050'):
            self.assertIn('PolicyRefreshM09',text(f'mobile/lib/screens/{name}.dart'),name)
        source=text('mobile/lib/services/policy_refresh_m09.dart')
        for token in ('Duration(seconds: 15)','sessionGeneration','account_id','_timer?.cancel()','removeObserver','AppLifecycleState.resumed','DashboardSyncM16.observePolicyRevision'):self.assertIn(token,source)
        self.assertNotIn('requestWithdrawalM01',source)
        self.assertIn('policySnapshotAvailable',text('mobile/lib/widgets/play_billing_m01.dart'))

    def test_direct_financial_writer_inventory_has_no_unreviewed_additions(self):
        import json
        pinned=json.loads(text('scripts/financial_writer_inventory_r268.json'))
        expected={(r['model'],r['file'],r['function'],r['operation']) for r in pinned}
        models={r['model'] for r in pinned};actual=set()
        for path in (ROOT/'backend').rglob('*.py'):
            if 'migrations' in path.parts or path.name.startswith('test_'):continue
            for func in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig'))):
                if not isinstance(func,ast.FunctionDef):continue
                for call in ast.walk(func):
                    if not isinstance(call,ast.Call) or not isinstance(call.func,ast.Attribute) or call.func.attr not in {'create','get_or_create','update_or_create','bulk_create','update','delete'}:continue
                    for model in {node.id for node in ast.walk(call.func.value) if isinstance(node,ast.Name)} & models:
                        actual.add((model,path.relative_to(ROOT).as_posix(),func.name,call.func.attr))
        self.assertEqual(actual,expected)
        self.assertIn('legacy_student_reward_allowed',calls('backend/accounts/commerce_m01.py','accrue_commission'))
        self.assertIn('legacy_student_reward_allowed',calls('backend/accounts/google_settlement_m01.py','google_commission'))
        for path,name in [('backend/accounts/commerce_m01.py','accrue_commission'),('backend/accounts/google_settlement_m01.py','google_commission')]:
            self.assertIn('accrue_legacy',calls(path,name))
        self.assertTrue({'legacy_commission_allowed','select_for_update','legacy_student_reward_allowed','source_key'} <= calls('backend/accounts/personal_policy_m13.py','accrue_legacy'))
        self.assertIn('programme_ready',calls('backend/accounts/commercial_collection_m15.py','collect'))
        self.assertIn('resolve',calls('backend/accounts/commercial_collection_m15.py','sign'))
