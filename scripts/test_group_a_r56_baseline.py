"""Exact incremental baseline and blocked-live acceptance checks."""
import json, tempfile, unittest
from pathlib import Path
from incremental_baseline_r56 import baseline, restore_baseline, migration_plan_path
from local_install_authority_m08 import permit, require_permit
from verify_target05612 import verify
ROOT=Path(__file__).resolve().parents[1]

class GroupABaselineR56(unittest.TestCase):
    def test_exact_r55_baseline_and_restoration(self):
        pin, manifest=baseline(ROOT)
        self.assertEqual(pin['revision'],'R55')
        self.assertEqual(len(manifest),1432)
        self.assertEqual(json.loads(migration_plan_path(ROOT).read_text())['expected_new_migrations'],['accounts.0050_legacy_mobile_session_r57','accounts.0051_academic_quota_m24','accounts.0052_m15_grouped_allocations_r72','accounts.0053_m15_case_allocation_r74','accounts.0054_dashboard_layout_r86','accounts.0055_m15_zero_refund_r86','accounts.0056_m15_nonbank_receipt_r87','accounts.0057_provider_credit_r94','accounts.0058_auth_throttle_r95','accounts.0059_infra_observation_r96','accounts.0060_infra_reservation_r97','accounts.0061_academic_sync_r98','accounts.0062_offline_grant_r99','accounts.0063_task_metadata_r100','accounts.0064_brain_state_r105','accounts.0065_infra_reconcile_r112','accounts.0066_browser_security_epoch_r113','accounts.0067_approved_price_defaults_r132','campus_gigs.0009_legacy_fence_r98','campus_pulse.0002_progress_delta_r96','cwic.0047_mixed_provider_batch_r72','cwic.0048_commercial_event_time_r75','cwic.0049_subscription_nonbank_clearing_r78','cwic.0050_expiry_indexes_r98','cwic.0051_android_restore_r109','cwic.0052_journal_indexes_r114','cwic.0053_resource_admission_r119','cwic.0054_opportunity_owner_block_r137','cwic.0055_career_ai_cache_r139'])
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(restore_baseline(ROOT,Path(tmp)),manifest)
            self.assertTrue(verify(Path(tmp),manifest,strict_inventory=True)['expected_paths_match'])
    def test_direct_authority_cannot_bypass_incomplete_candidate(self):
        with self.assertRaisesRegex(ValueError,'acceptance incomplete'):
            permit(ROOT,ROOT,ROOT,'0'*64)
        with self.assertRaisesRegex(ValueError,'acceptance incomplete'):
            require_permit(ROOT,ROOT,ROOT)

    def test_offline_migration_inventory_is_read_only_and_exact(self):
        from incremental_baseline_r56 import offline_migration_inventory
        from unittest.mock import patch
        with patch('builtins.__import__', wraps=__import__) as imp:
            result=offline_migration_inventory(ROOT,'CANDIDATE_SOURCE_SHA256_R296.json')
        self.assertFalse(any(c.args[0].startswith('django') for c in imp.call_args_list))
        self.assertEqual(result['new_migrations'],45)
        self.assertEqual(len(result['not_in_historical_approved_plan']),16)
        self.assertIn('accounts.0077_m51a_opay_reward_evidence',result['not_in_historical_approved_plan'])
        self.assertFalse(result['runtime_graph_verified']);self.assertFalse(result['migration_execution_authorized'])
        pos={key:i for i,key in enumerate(result['static_local_order'])}
        for key,row in result['migrations'].items():
            for dep in row['local_dependencies']:
                if dep in pos:self.assertLess(pos[dep],pos[key])

    def test_offline_inventory_rejects_external_manifest_path(self):
        from incremental_baseline_r56 import offline_migration_inventory
        with self.assertRaisesRegex(ValueError,'package-local'):
            offline_migration_inventory(ROOT,'../candidate.json')

    def test_offline_inventory_refuses_cycle_and_drift(self):
        from incremental_baseline_r56 import offline_migration_inventory,sha
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); directory=root/'backend/example/migrations'; directory.mkdir(parents=True)
            a=directory/'0001_a.py'; b=directory/'0002_b.py'
            a.write_text("class Migration:\n    dependencies=[('example','0002_b')]\n")
            b.write_text("class Migration:\n    dependencies=[('example','0001_a')]\n")
            manifest={p.relative_to(root).as_posix():sha(p.read_bytes()) for p in (a,b)}
            (root/'candidate.json').write_text(json.dumps(manifest))
            with patch('incremental_baseline_r56.baseline',return_value=({},{})):
                with self.assertRaisesRegex(ValueError,'Cycle'):
                    offline_migration_inventory(root,'candidate.json')
                a.write_text('unexpected change')
                with self.assertRaisesRegex(ValueError,'fingerprint mismatch'):
                    offline_migration_inventory(root,'candidate.json')
