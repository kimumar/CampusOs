"""Portable M25B source acceptance and regression checks; no Django DB or model required."""
import ast
import hashlib
import json
import sys
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'backend' / 'cwic'))
sys.path.insert(0, str(ROOT / 'backend' / 'accounts'))

from cwic.ai_quota_rules_m25b import (
    CORE_DAILY_FREE, CORE_DAILY_PLUS, FREE_PROMO_DAILY, FREE_PROMO_MONTHLY,
    PLUS_GENERATION_DAILY, PLUS_GENERATION_MONTHLY, GLOBAL_ALLOCATION_PERCENT,
    canonical_request_id, require_request_id, lane_allocation, quota_limits, request_hash,
    validate_global_lane_state, windows,
)
from cwic.internal_promotions_m25b import PREAPPROVED, PROMOTIONS, VERSION, for_placement, fallback_for_placement


class M25BPolicyTests(unittest.TestCase):
    def test_approved_shared_quotas(self):
        self.assertEqual((CORE_DAILY_FREE, CORE_DAILY_PLUS), (30, 150))
        self.assertEqual((FREE_PROMO_DAILY, FREE_PROMO_MONTHLY), (0, 0))
        self.assertEqual((PLUS_GENERATION_DAILY, PLUS_GENERATION_MONTHLY), (10, 200))
        self.assertEqual(quota_limits('free'), {
            'core_daily': 30, 'generation_daily': 0, 'generation_monthly': 0})
        self.assertEqual(quota_limits('plus'), {
            'core_daily': 150, 'generation_daily': 10, 'generation_monthly': 200})
        with self.assertRaises(ValueError):
            quota_limits('trial')

    def test_lagos_daily_and_calendar_month_windows(self):
        before = datetime(2026, 12, 11, 22, 59, tzinfo=ZoneInfo('UTC'))
        after = datetime(2026, 12, 11, 23, 1, tzinfo=ZoneInfo('UTC'))
        self.assertNotEqual(windows(before)['day'], windows(after)['day'])
        dec = datetime(2026, 12, 31, 22, 59, tzinfo=ZoneInfo('UTC'))
        jan = datetime(2026, 12, 31, 23, 1, tzinfo=ZoneInfo('UTC'))
        self.assertEqual(str(windows(dec)['month']), '2026-12-01')
        self.assertEqual(str(windows(jan)['month']), '2027-01-01')
        with self.assertRaises(ValueError):
            windows(datetime(2026, 12, 11, 12))

    def test_global_lane_state_rejects_future_windows_and_invalid_counters(self):
        current = 20702
        valid = {
            'paid_academic': (current, 5760),
            'free_promo': (current, 600),
            'career_discovery': (current - 1, 720),
        }
        self.assertEqual(validate_global_lane_state(valid, current), {
            'paid_academic': 5760, 'free_promo': 600, 'career_discovery': 0,
        })
        invalid_states = [
            {**valid, 'career_discovery': (current + 1, 0)},
            {**valid, 'career_discovery': (current, -1)},
            {**valid, 'career_discovery': (True, 0)},
            {k: v for k, v in valid.items() if k != 'career_discovery'},
        ]
        for state in invalid_states:
            with self.assertRaises(ValueError):
                validate_global_lane_state(state, current)

    def test_idempotency_key_is_canonical_and_account_domain_bound(self):
        import uuid
        key = str(uuid.uuid4())
        self.assertEqual(canonical_request_id(key), key)
        with self.assertRaises(ValueError):
            canonical_request_id(key.upper())
        with self.assertRaises(ValueError):
            canonical_request_id('not-a-uuid')
        self.assertEqual(require_request_id(key), key)
        for invalid in (None, '', 'not-a-uuid'):
            with self.assertRaises(ValueError):
                require_request_id(invalid)
        secret = 'test-secret-long-enough-for-hmac'
        digest = request_hash(secret, 'account-a', 'core', key, {'q': 'first'})
        self.assertEqual(digest, request_hash(secret, 'account-a', 'core', key, {'q': 'changed'}))
        self.assertNotEqual(digest, request_hash(secret, 'account-b', 'core', key))
        self.assertNotEqual(digest, request_hash(secret, 'account-a', 'generation', key))

    def test_compute_lanes_and_one_way_plus_borrowing_policy(self):
        self.assertEqual(GLOBAL_ALLOCATION_PERCENT, {
            'paid_academic': 80, 'free_promo': 0, 'career_discovery': 10})
        self.assertEqual(lane_allocation(7200, 'paid_academic'), 5760)
        self.assertEqual(lane_allocation(7200, 'free_promo'), 0)
        self.assertEqual(lane_allocation(7200, 'career_discovery'), 720)
        with self.assertRaises(ValueError):
            lane_allocation(7200, 'unknown')


class M25BSourceAuditTests(unittest.TestCase):
    def read(self, relative):
        return (ROOT / relative).read_text(encoding='utf-8-sig')

    def test_internal_plus_promotions_are_static_immutable_and_content_only(self):
        self.assertTrue(PREAPPROVED)
        self.assertTrue(VERSION.startswith('R164-'))
        self.assertGreaterEqual(len(PROMOTIONS), 3)
        placements = {item['placement'] for item in PROMOTIONS}
        self.assertEqual(placements, {'home', 'academic_tools', 'campus_life'})
        self.assertIsNone(for_placement('career_locked_preview'))
        self.assertIsNone(for_placement('../anything'))
        self.assertIsNotNone(for_placement('home'))
        self.assertIsNone(for_placement('missing'))
        self.assertIsNone(fallback_for_placement('home', paid_campaign_available=True, eligible_for_internal_promotion=True))
        self.assertIsNone(fallback_for_placement('home', paid_campaign_available=False, eligible_for_internal_promotion=False))
        self.assertIsNotNone(fallback_for_placement('home', paid_campaign_available=False, eligible_for_internal_promotion=True))
        self.assertIsNone(fallback_for_placement('missing', paid_campaign_available=False, eligible_for_internal_promotion=True))
        self.assertIsNone(fallback_for_placement('home', paid_campaign_available=1, eligible_for_internal_promotion=True))
        for item in PROMOTIONS:
            self.assertTrue(item['headline'])
            self.assertTrue(item['body'])
            self.assertIn('Advanced Campus AI', item['benefits'])
            self.assertIn('An ad-free experience', item['benefits'])
            self.assertIsInstance(item['benefits'], tuple)
        source = self.read('backend/cwic/internal_promotions_m25b.py')
        tree = ast.parse(source)
        imports = [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
        self.assertEqual(len(imports), 1)
        self.assertEqual(imports[0].module, 'types')
        for token in ('import django', 'import http', 'ollama', 'AIQuotaBucket',
                      'AcademicUsage', 'threading', 'requests.', '.objects', 'def generate'):
            self.assertNotIn(token.lower(), source.lower())

    def test_free_promotional_inference_is_narrow_and_disabled_by_default(self):
        settings = self.read('backend/config/settings.py')
        env = self.read('deploy048/.env.production.example')
        feature = self.read('backend/cwic/feature_gateway_r158.py')
        self.assertIn('CW_FREE_PROMO_INFERENCE_ENABLED = os.environ.get("CW_FREE_PROMO_INFERENCE_ENABLED","0") == "1"', settings)
        self.assertIn('CW_FREE_PROMO_INFERENCE_ENABLED=0', env)
        self.assertIn("'free_promo':('academic_coach','study')", feature)
        self.assertIn("if origin == 'free_promo':", feature)
        self.assertIn('never authorize this historical adapter',feature)
        self.assertIn('generation_entitlement_r99', feature)
        self.assertNotIn("'free_promo':('gigs'", feature)
        self.assertNotIn("'free_promo':('opportunities'", feature)

    def test_student_generation_verifies_installed_model_before_quota_reservation(self):
        source = self.read('backend/cwic/academic_assistant_views_r90.py')
        tree = ast.parse(source)
        run_paid = next(node for node in ast.walk(tree)
                        if isinstance(node, ast.FunctionDef) and node.name == 'run_paid')
        calls = sorted((node.lineno, node.func.id) for node in ast.walk(run_paid)
                       if isinstance(node, ast.Call) and isinstance(node.func, ast.Name))
        verify_lines = [line for line, name in calls if name == 'verify_installed']
        scope_lines = [line for line, name in calls if name == 'scope']
        self.assertTrue(verify_lines and scope_lines)
        self.assertLess(min(verify_lines), min(scope_lines))
        self.assertGreaterEqual(len(verify_lines), 3)

    def test_all_model_posts_are_inventory_scoped(self):
        backend = ROOT / 'backend'
        posts = set()
        for path in backend.rglob('*.py'):
            if path.name.startswith('test_'):
                continue
            try:
                tree = ast.parse(path.read_text(encoding='utf-8-sig'))
            except (SyntaxError, UnicodeDecodeError) as exc:
                self.fail(f'Production Python parse failure: {path}: {exc}')
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute) or node.func.attr != 'request':
                    continue
                if len(node.args) >= 2 and all(isinstance(a, ast.Constant) for a in node.args[:2]):
                    if node.args[0].value == 'POST' and node.args[1].value == '/api/generate':
                        posts.add(path.relative_to(backend).as_posix())
        self.assertEqual(posts, {
            'cwic/academic_generation_r90.py',
            'cwic/semantic_safety_r131.py',
            'cwic/career_ai_r139.py',
            'cwic/vision_generation_r187.py',
        })
        vision=self.read('backend/cwic/vision_generation_r187.py')
        self.assertIn('connection=LocalModelConnection',vision)
        self.assertIn('accepted_vision(policy)',vision)
        self.assertIn('with scope(',vision)
        self.assertIn('with admission(',vision)
        transport = self.read('backend/cwic/academic_generation_r90.py')
        gateway = self.read('backend/cwic/inference_gateway_r136.py')
        self.assertIn('authorize_transport(method,url,body)', transport)
        self.assertIn('def authorize_transport(method,path,body):', gateway)
        self.assertIn('grant.check()', gateway)
        self.assertIn('maximum=3', self.read('backend/cwic/academic_assistant_views_r90.py'))
        self.assertIn("scope('career_discovery'", self.read('backend/cwic/career_ai_r139.py'))
        benchmark=self.read('backend/cwic/replacement_benchmark_r187.py')
        self.assertIn("OLLAMA_NO_CLOUD='1'", benchmark)
        self.assertIn('PORT=11435', benchmark)
        self.assertNotIn('staging_benchmark_principal()', benchmark)

    def test_single_cross_process_model_slot_and_no_queue(self):
        gateway = self.read('backend/cwic/inference_gateway_r136.py')
        self.assertIn("MODEL_SLOT_KEY='private-model-inference-slot-m25b'", gateway)
        self.assertIn('MODEL_SLOT_LEASE_SECONDS=135', gateway)
        # R217+ bounded-compute recovery adds a private recursion guard; the
        # no-argument caller still acquires the exact same shared DB row.
        tree=ast.parse(gateway)
        acquire=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_acquire_model_slot')
        self.assertEqual([a.arg for a in acquire.args.kwonlyargs],['_recovered'])
        self.assertEqual([ast.literal_eval(a) for a in acquire.args.kw_defaults],[False])
        body=ast.get_source_segment(gateway,acquire)
        for requirement in ('transaction.atomic(durable=True)','lock(MODEL_SLOT_KEY)','if row.window>now','row.window=now+MODEL_SLOT_LEASE_SECONDS','row.reserved_bytes=token','_confirmed_stale_stop(row.reserved_bytes,now)','if _recovered:raise AdmissionDenied','_recover_stale_adaptive()','_acquire_model_slot(_recovered=True)'):
            self.assertIn(requirement,body)
        release=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_release_model_slot')
        release_body=ast.get_source_segment(gateway,release)
        for requirement in ('transaction.atomic(durable=True)','lock(MODEL_SLOT_KEY)','row.reserved_bytes==token',".get('inflight')",".get('adaptive')",".get('bounded')",".get('guard_pending')"):
            self.assertIn(requirement,release_body)
        self.assertIn('def _check_model_slot(token):', gateway)
        self.assertIn('def _release_model_slot(token):', gateway)
        scope = gateway[gateway.index('def scope('):]
        self.assertIn('_acquire_model_slot()', scope)
        self.assertIn('_check_model_slot(slot_token)', scope)
        self.assertIn('_release_model_slot(slot_token)', scope)
        self.assertIn("paid_demand()", scope)
        self.assertNotIn('queue.put', gateway)
        self.assertNotIn('ThreadPoolExecutor', gateway)
        migration = self.read('backend/accounts/migrations/0068_ai_quota_m25b.py')
        self.assertNotIn('ResourceAdmissionR119', migration)

    def test_every_http_generation_boundary_requires_idempotency_key(self):
        for relative in (
            'backend/cwic/chat_api_r161.py',
            'backend/accounts/chat_web_r161.py',
            'backend/cwic/academic_assistant_views_r90.py',
            'backend/accounts/generation_web_r158.py',
        ):
            source = self.read(relative)
            self.assertIn("require_request_id(request.headers.get('Idempotency-Key'))", source, relative)
        settings = self.read('backend/config/settings.py')
        self.assertIn('"idempotency-key"', settings)
        mobile = self.read('mobile/lib/services/auth_api.dart')
        self.assertIn("request.headers['Idempotency-Key']=", mobile)
        self.assertIn('idempotencyKey', mobile)

    def test_chat_reads_all_quota_status_before_consuming_core_allowance(self):
        source = self.read('backend/cwic/chat_service_r161.py')
        tree = ast.parse(source)
        reserve = next(node for node in ast.walk(tree)
                       if isinstance(node, ast.FunctionDef) and node.name == 'reserve')
        calls = sorted((node.lineno, node.func.id) for node in ast.walk(reserve)
                       if isinstance(node, ast.Call) and isinstance(node.func, ast.Name))
        names = [name for _, name in calls]
        self.assertIn('generation_status', names)
        self.assertIn('reserve_core', names)
        self.assertLess(names.index('generation_status'), names.index('reserve_core'))

    def test_device_first_chat_has_no_server_transcript_archive(self):
        service = self.read('backend/cwic/chat_service_r161.py')
        self.assertNotIn('.objects', service)
        self.assertNotIn('ChatTranscript', service)
        self.assertIn('AIQuotaBucketM25B', self.read('backend/cwic/ai_quota_m25b.py'))
        quota = self.read('backend/cwic/ai_quota_m25b.py')
        self.assertIn('request_hashes', quota)
        # R35B signs exact device-held reuse material transiently. Prohibit
        # persistence, rather than prohibiting the word 'question' in a read-only
        # eligibility check. Check the actual storage schema and every direct
        # quota bucket write against the existing compact fields.
        model_source=self.read('backend/accounts/models.py')
        model=next(n for n in ast.parse(model_source).body if isinstance(n,ast.ClassDef) and n.name=='AIQuotaBucketM25B')
        fields={n.targets[0].id for n in model.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name)}
        self.assertEqual(fields,{'user','kind','window_start','used','request_hashes','created_at','updated_at'})
        tree=ast.parse(quota)
        for name in ('reserve_core_locked','reserve_generation_locked'):
            fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
            writes=[n for n in ast.walk(fn) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Attribute) and t.attr=='request_hashes' for t in n.targets)]
            self.assertTrue(writes)
            for n in writes:
                self.assertIsInstance(n.value,ast.List);self.assertEqual(ast.dump(n.value.elts[-1]),ast.dump(ast.Name(id='digest',ctx=ast.Load())))
            text=ast.get_source_segment(quota,fn)
            self.assertIn('digest = request_hash(',text)
        receipt=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='issue_reuse_receipt')
        self.assertFalse(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in ('save','create','update','get_or_create','update_or_create','bulk_create','bulk_update') for n in ast.walk(receipt)))
        # Behavior: raw prompt/answer/excerpt changes cannot affect the keyed
        # idempotency digest or become stored content.
        key='00000000-0000-4000-8000-000000000001';secret='synthetic-secret-at-least-sixteen'
        a=request_hash(secret,'student-a','core',key,{'question':'PRIVATE-A','excerpt':'PRIVATE-B'})
        b=request_hash(secret,'student-a','core',key,{'question':'PRIVATE-C','excerpt':'PRIVATE-D'})
        self.assertEqual(a,b);self.assertRegex(a,r'^[0-9a-f]{64}$')
        self.assertNotEqual(a,request_hash(secret,'student-b','core',key,{}))
        web = self.read('backend/accounts/static/accounts/chat_ui_r161.js')
        mobile = self.read('mobile/lib/screens/campus_ai_r161.dart')
        self.assertIn('localStorage', web)
        self.assertIn('ChatVaultR161', mobile)
        self.assertIn('Idempotency-Key', web)

    def test_current_lineage_billing_files_unchanged(self):
        # Do not reset the R182 baseline. Exact, individually enumerated source
        # transitions are pinned to retained predecessor manifests. Changes not
        # in this recorded history still fail, including changes to old files.
        from lineage_transitions_r330 import verify_recorded_lineage
        final=verify_recorded_lineage(ROOT)
        manifest=json.loads(self.read('validation-evidence/r183/R182_CURRENT_LINEAGE_BASELINE.json'))
        self.assertGreaterEqual(len(manifest['billing_files']),80)
        for item in manifest['billing_files']:
            path=ROOT/item['path'];self.assertTrue(path.is_file(),item['path'])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),final[item['path']],item['path'])
        # Keep the original exact historical Pulse replacement check.
        item=next(x for x in manifest['billing_files'] if x['path']=='backend/accounts/test_subscription055i.py')
        original=ROOT/'validation-evidence/r196/superseded-r195'/item['path']
        self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(),item['sha256'])
        expected=original.read_text().replace('self.assertFalse(is_eligible(self.user));self.assertFalse(eligible_users().filter(pk=self.user.pk).exists())','self.assertTrue(is_eligible(self.user));self.assertTrue(eligible_users().filter(pk=self.user.pk).exists())')
        expected=expected.replace('for name,user,expected in rows:\n                with self.subTest(name=name):\n                    self.assertEqual(is_eligible(user),expected)\n                    self.assertEqual(user.pk in ids,expected)', 'for name,user,legacy_expected in rows:\n                # M24 superseded historical subscription-only Pulse access.\n                expected=user.is_active and user.email_verified\n                with self.subTest(name=name):\n                    self.assertEqual(is_eligible(user),expected)\n                    self.assertEqual(user.pk in ids,expected)')
        self.assertEqual((ROOT/item['path']).read_text(),expected)
        # Still require the original M28B authorization projection and locking.
        source=self.read('backend/accounts/subscription055i.py')
        self.assertIn("result['advanced_generation_eligible']=bool(result['paid_access'] and result['features'].get('academics') and eligible(user,now))",source)
        self.assertIn('@transaction.atomic\ndef status(',source)
        self.assertIn('user=user.__class__.objects.select_for_update().get(pk=user.pk)',source)

    def test_current_lineage_account_model_classes_preserved(self):
        from lineage_transitions_r330 import verify_recorded_lineage
        path='backend/accounts/models.py';final=verify_recorded_lineage(ROOT)
        self.assertEqual(hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),final[path])
        manifest=json.loads(self.read('validation-evidence/r183/R182_CURRENT_LINEAGE_BASELINE.json'))
        source=self.read(path);old=(ROOT/'validation-evidence/r194/original-r193'/path).read_text()
        def classes(text):return {n.name:ast.get_source_segment(text,n) for n in ast.parse(text).body if isinstance(n,ast.ClassDef)}
        current=classes(source);parent=classes(old)
        self.assertEqual({k:hashlib.sha256(v.encode()).hexdigest() for k,v in parent.items()},manifest['class_hashes'])
        changed={'StudentUserQuerySet','StudentUser','RewardEvidenceCaptureAttemptM13','SettledPaymentEvidenceM13','AIQuotaBucketM25B'}
        added={'CommunityAmbassadorCohortM48A','CommunityAmbassadorMembershipM48A','CommunityOutreachAttendanceM48C','CommunityOutreachEventM48C','CommunityTrainingCredentialM48B','CommunityTrainingProgressM48B'}
        self.assertEqual(set(current)-set(parent),added)
        self.assertEqual({k for k in parent if current.get(k)!=parent[k]},changed)
        # Preserve every unaffected historical class byte-for-byte, not only
        # its name; the five changed classes are pinned as part of the exact
        # model transition and independently tested for the actual safeguards.
        for k in set(parent)-changed:self.assertEqual(current[k],parent[k],k)
        self.assertIn('TrustedSession, AndroidRestoreCredentialR109',current['StudentUserQuerySet'])
        self.assertIn('revoked_at=now',current['StudentUserQuerySet'])
        self.assertIn('return trial_expiry(self)',current['StudentUser'])
        self.assertIn('current_expiry(d,now)',current['StudentUser'])
        self.assertIn("('opay','OPay')",current['RewardEvidenceCaptureAttemptM13'])
        self.assertIn("provider__in=['paystack','google','opay']",current['SettledPaymentEvidenceM13'])
        self.assertIn("kind='core_daily', used__lte=500",current['AIQuotaBucketM25B'])
        self.assertIn('used__lte=200',current['AIQuotaBucketM25B'])
        self.assertIn('AIQuotaBucketM25B',current)

    def test_quota_migration_is_additive_only(self):
        migration = self.read('backend/accounts/migrations/0068_ai_quota_m25b.py')
        tree = ast.parse(migration)
        creates = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'CreateModel']
        self.assertEqual(len(creates), 1)
        self.assertIn("name='AIQuotaBucketM25B'", migration)
        for forbidden in ('AlterField', 'DeleteModel', 'RemoveField', 'RunPython'):
            self.assertNotIn(forbidden, migration)

    def test_static_promotion_consumer_scope_and_quota_migration(self):
        source = self.read('backend/accounts/migrations/0068_ai_quota_m25b.py')
        self.assertNotIn('GooglePurchase', source)
        self.assertNotIn('Paystack', source)
        manifest = json.loads(self.read('validation-evidence/r183/R182_CURRENT_LINEAGE_BASELINE.json'))
        allowed = set(manifest['promotion_python_consumers'])
        for path in (ROOT / 'backend').rglob('*.py'):
            if path.name.startswith('test_'):
                continue
            if 'internal_promotions_m25b' in path.read_text(encoding='utf-8-sig'):
                self.assertIn(path.relative_to(ROOT).as_posix(), allowed)
        from accounts.promotion_config_rules_r177 import DEFAULT, validate
        self.assertEqual(validate(DEFAULT), DEFAULT)
        for key in DEFAULT:
            with self.assertRaises(ValueError):
                validate(dict(DEFAULT, **{key: dict(DEFAULT[key], ai_prompt='generate')}))
        for path in allowed:
            source = self.read(path)
            self.assertNotIn('LocalModelConnection', source)
            self.assertNotIn('inference_gateway', source)
            self.assertNotIn('reserve_student_inference', source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
