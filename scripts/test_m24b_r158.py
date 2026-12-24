"""Portable shared inference admission regressions with synthetic DB/transport.
The ORM-native quota tests are separately staged in test_m25b_r164_native.py.
"""
import json,sys,unittest,tempfile,os,copy,uuid
from datetime import datetime,timezone,timedelta
from pathlib import Path
from types import ModuleType,SimpleNamespace
from contextlib import contextmanager,ExitStack
from unittest.mock import patch
from cwic import inference_budget_r158 as budget
from cwic import inference_gateway_r136 as gateway
from cwic.inference_gateway_r136 import scope,authorize_transport,AdmissionDenied,staging_benchmark_principal
from cwic.model_admission_r96 import _fenced
from cwic import career_ai_r139 as career
from cwic import model_policy_r99
from cwic.model_identity_r180 import MODEL
from cwic.capacity_rules_m27b import DEFAULT
from cwic.ai_quota_rules_m25b import windows,request_hash,CORE_DAILY_FREE,CORE_DAILY_PLUS,FREE_PROMO_DAILY,FREE_PROMO_MONTHLY,PLUS_GENERATION_DAILY,PLUS_GENERATION_MONTHLY
class CoreQuotaExceeded(ValueError):pass
class QuotaStateError(ValueError):pass
class QuotaReplay(ValueError):
    def __init__(self,message='Request replayed.',code='ai_request_replayed'):
        super().__init__(message);self.code=code
class GenerationQuotaExceeded(ValueError):
    def __init__(self,retry,message='Generation allowance exhausted.'):
        super().__init__(message);self.retry=retry
from accounts.throttle_rules_r95 import rolling
from test_m18a_r136 import model_body
ROOT=Path(__file__).resolve().parents[1]
POLICY={'model':MODEL,'digest':'a'*64,'evidence_sha256':'b'*64,'expires_at':'2027-01-01T00:00:00+00:00','per_minute':2,'per_day':4}
NOW=datetime(2026,12,11,8,tzinfo=timezone.utc)
SECRET='test-secret-long-enough-for-hmac'

class Budget(unittest.TestCase):
    def setUp(self):
        self.now=NOW;self.auto=True;self.rows={};self.history={};self.events=[];self.cap=(480,'owner-evidence');self.authorized=True
        self.core_used={};self.core_hashes={};self.gen_daily={};self.gen_monthly={};self.gen_daily_hashes={};self.gen_monthly_hashes={}
        mods={name:ModuleType(name) for name in ('django.utils','django.db','accounts.throttle_store_r95','cwic.resource_admission_r119')}
        mods['django.utils'].timezone=SimpleNamespace(now=lambda:self.now)
        @contextmanager
        def atomic(*,durable):
            self.assertTrue(durable);self.events.append('transaction')
            previous=self.auto;self.auto=False
            snapshot=(copy.deepcopy(self.rows),copy.deepcopy(self.history),copy.deepcopy(self.core_used),copy.deepcopy(self.core_hashes),copy.deepcopy(self.gen_daily),copy.deepcopy(self.gen_monthly),copy.deepcopy(self.gen_daily_hashes),copy.deepcopy(self.gen_monthly_hashes))
            try:yield
            except Exception:
                (self.rows,self.history,self.core_used,self.core_hashes,self.gen_daily,self.gen_monthly,self.gen_daily_hashes,self.gen_monthly_hashes)=snapshot
                raise
            finally:self.auto=previous
        mods['django.db'].transaction=SimpleNamespace(get_autocommit=lambda:self.auto,atomic=atomic)
        def lock(key):
            self.events.append(key)
            return self.rows.setdefault(key,SimpleNamespace(window=0,reserved_bytes=0,inference_meta={},save=lambda **kw:None))
        mods['cwic.resource_admission_r119'].lock=lock
        def reserve(lane,now,period,limit):
            key=(lane,period);ok,h,retry=rolling(self.history.get(key,[]),now,period,limit)
            if ok:self.history[key]=h
            return ok,key,retry
        mods['accounts.throttle_store_r95'].reserve_sliding=reserve
        stack=ExitStack();self.addCleanup(stack.close)
        stack.enter_context(patch.dict(sys.modules,mods))
        # Synthetic reservation fixtures only; real activation is tested separately.
        stack.enter_context(patch('accounts.ai_transition_rules_r177.require_transport',return_value=None))
        stack.enter_context(patch('cwic.capacity_m27b.current',return_value=(0,dict(DEFAULT,free_promo=True))))
        stack.enter_context(patch.object(model_policy_r99,'configured_policy',side_effect=lambda:POLICY.copy()))
        self.capacity=stack.enter_context(patch.object(budget,'capacity',side_effect=lambda p:self.cap))
        self.quiet_patch=stack.enter_context(patch.object(gateway,'_free_promo_spare_capacity_check',side_effect=self.check_quiet))
        self.slot_check_patch=stack.enter_context(patch.object(gateway,'_check_model_slot',side_effect=self.check_model_slot))
        self.reserve_patch=stack.enter_context(patch.object(budget,'reserve_student_inference',side_effect=self.fake_student_reservation))

    def check_model_slot(self,token):
        row=self.rows.get(gateway.MODEL_SLOT_KEY)
        if row is None or row.reserved_bytes!=token or row.window<=int(self.now.timestamp()):
            raise AdmissionDenied('Shared model slot expired.')

    def check_quiet(self):
        marker=self.rows.get(career.PAID_DEMAND)
        last=marker.window if marker else 0
        if int(self.now.timestamp())-last<career.QUIET_SECONDS:
            raise AdmissionDenied('Paid student demand has priority.')

    def fake_student_reservation(self,account,policy,safe,lane,request_id,request_payload=None,*,check=None,slot_token=None,maximum=3,vision=False,stage_plan=None):
        from django.db import transaction
        from accounts.throttle_store_r95 import reserve_sliding
        from cwic.ai_quota_rules_m25b import next_reset_seconds
        if not transaction.get_autocommit():raise ValueError('Inference reservation must start from autocommit')
        period=windows(self.now);day=period['day'];month=period['month']
        with transaction.atomic(durable=True):
            if lane=='free_promo':career.free_promo_priority_locked(self.now)
            elif lane=='paid_academic':career.paid_demand_locked(self.now)
            tier='plus' if lane=='paid_academic' else 'free'
            core_key=(account,day);core_limit=CORE_DAILY_PLUS if tier=='plus' else CORE_DAILY_FREE
            ch=request_hash(SECRET,account,'core',request_id,request_payload)
            hashes=self.core_hashes.setdefault(core_key,set())
            if ch in hashes:raise QuotaReplay(code='core_request_replayed')
            if self.core_used.get(core_key,0)>=core_limit:raise CoreQuotaExceeded()
            hashes.add(ch);self.core_used[core_key]=self.core_used.get(core_key,0)+1
            gd=(account,day);gm=(account,month);gh=request_hash(SECRET,account,'generation',request_id,request_payload)
            dh=self.gen_daily_hashes.setdefault(gd,set());mh=self.gen_monthly_hashes.setdefault(gm,set())
            if (gh in dh)!=(gh in mh):raise QuotaStateError('Daily and monthly replay indexes differ')
            if gh in dh:raise QuotaReplay(code='generation_request_replayed')
            dlimit=PLUS_GENERATION_DAILY if tier=='plus' else FREE_PROMO_DAILY
            mlimit=PLUS_GENERATION_MONTHLY if tier=='plus' else FREE_PROMO_MONTHLY
            if self.gen_daily.get(gd,0)>=dlimit:raise GenerationQuotaExceeded(next_reset_seconds(self.now,period['next_day']))
            if self.gen_monthly.get(gm,0)>=mlimit:raise GenerationQuotaExceeded(next_reset_seconds(self.now,period['next_month']))
            dh.add(gh);mh.add(gh);self.gen_daily[gd]=self.gen_daily.get(gd,0)+1;self.gen_monthly[gm]=self.gen_monthly.get(gm,0)+1
            for span,limit in ((60,policy['per_minute']),(86400,policy['per_day'])):
                accepted,_,retry=reserve_sliding('private-generation:'+account,self.now.timestamp(),span,limit)
                if not accepted:raise budget.QuotaDenied(retry)
            budget._reserve_global_locked(safe,lane)
            if check is not None:check()

    @contextmanager
    def paid(self,account='1',maximum=3,request_id=None,payload=None):
        with _fenced(lambda:None) as fence,scope('paid_academic',MODEL,fence=fence,authorize=lambda:self.authorized,maximum=maximum,account=account,request_id=request_id or str(uuid.uuid4()),request_payload=payload or {'q':'test'},policy=POLICY.copy()):yield

    @contextmanager
    def free_promo(self,account='free-1',request_id=None,payload=None):
        with patch.object(gateway,'_free_promo_enabled',return_value=True):
            with _fenced(lambda:None) as fence,scope('free_promo',MODEL,fence=fence,authorize=lambda:self.authorized,maximum=3,account=account,request_id=request_id or str(uuid.uuid4()),request_payload=payload or {'q':'sample'},policy=POLICY.copy()):yield

    @contextmanager
    def discovery(self):
        with _fenced(lambda:None) as fence,career._principal(MODEL,lambda:None),scope('career_discovery',MODEL,fence=fence,authorize=lambda:True,maximum=3,policy=POLICY.copy()):yield

    def post(self,model=MODEL):authorize_transport('POST','/api/generate',model_body(model))

    def test_all_three_passes_count_one_conservative_reservation(self):
        rid=str(uuid.uuid4())
        with self.paid(request_id=rid):
            for _ in range(3):self.post()
            with self.assertRaises(AdmissionDenied):self.post()
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        self.assertEqual(self.rows[budget.GLOBAL_LANE_KEYS['paid_academic']].reserved_bytes,120)
        self.assertEqual(self.core_used[('1',windows(self.now)['day'])],1)
        self.assertEqual(self.gen_daily[('1',windows(self.now)['day'])],1)
        with self.assertRaises(AdmissionDenied):self.post()

    def test_shared_account_across_origins_and_idempotent_retry(self):
        rid1=str(uuid.uuid4());rid2=str(uuid.uuid4())
        for rid in (rid1,rid2):
            with self.paid(request_id=rid,payload={'question':'same account'}):self.post()
        with self.assertRaises(QuotaReplay):
            with self.paid(request_id=rid2,payload={'question':'modified retry'}):self.post()
        self.assertEqual(self.core_used[('1',windows(self.now)['day'])],2)
        self.assertEqual(self.gen_daily[('1',windows(self.now)['day'])],2)
        with self.paid('2'):self.post()
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,360)

    def test_free_promotional_allowance_is_shared_and_bounded(self):
        # R286-OWNER1 supersedes the historical 1/day, 3/month allowance.
        self.cap=(7200,'owner-evidence')
        for day in range(4):
            self.now=NOW+timedelta(days=day)
            with self.assertRaises(AdmissionDenied):
                with self.free_promo(request_id=str(uuid.uuid4())):self.post()
        self.assertFalse(self.gen_monthly);self.assertFalse(self.gen_daily);self.assertFalse(self.core_used)
        self.assertNotIn(budget.GLOBAL_KEY,self.rows)

    def test_free_promo_stops_when_paid_demand_is_recent(self):
        self.cap=(7200,'owner-evidence')
        with self.paid('plus-1'):self.post()
        with self.assertRaises(AdmissionDenied):
            with self.free_promo():self.post()
        self.assertEqual(self.gen_daily.get(('free-1',windows(self.now)['day']),0),0)

    def test_global_lanes_and_plus_can_borrow_unused_optional_share(self):
        self.cap=(1200,'owner-evidence')
        with self.assertRaises(AdmissionDenied):
            with self.free_promo():self.post()
        with self.discovery():self.post()
        for i in range(9):
            with self.paid(str(i+1)):self.post()
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,1200)
        self.assertEqual(getattr(self.rows.get(budget.GLOBAL_LANE_KEYS['free_promo']),'reserved_bytes',0),0)
        self.assertEqual(self.rows[budget.GLOBAL_LANE_KEYS['career_discovery']].reserved_bytes,120)
        self.assertEqual(self.rows[budget.GLOBAL_LANE_KEYS['paid_academic']].reserved_bytes,1080)
        with self.assertRaises(budget.QuotaDenied):
            with self.paid('overflow'):self.post()

    def test_plus_uses_idle_optional_capacity_but_optional_cannot_borrow_plus(self):
        self.cap=(1200,'owner-evidence')
        for i in range(10):
            with self.paid('plus-'+str(i)):self.post()
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,1200)
        with patch.object(gateway,'_free_promo_spare_capacity_check',return_value=None),patch.object(career,'free_promo_priority_locked',return_value=True):
            with self.assertRaises(AdmissionDenied):
                with self.free_promo():self.post()
        with patch.object(career,'free_promo_priority_locked',return_value=True):
            with self.assertRaises(budget.QuotaDenied):
                with self.discovery():self.post()

    def test_failed_call_is_conservatively_reserved_and_retry_cannot_bypass(self):
        with self.assertRaises(OSError):
            with self.paid():self.post();raise OSError('synthetic failure')
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        with self.paid(request_id=str(uuid.uuid4())):self.post()
        with self.assertRaises(budget.QuotaDenied):
            with self.paid(request_id=str(uuid.uuid4())):pass

    def test_expired_or_changed_capacity(self):
        self.capacity.side_effect=ValueError('review expired')
        with self.assertRaises(ValueError):
            with self.paid():pass
        self.assertFalse(self.rows);self.assertFalse(self.history);self.assertFalse(self.core_used)
        self.capacity.side_effect=lambda p:self.cap
        with self.assertRaises(AdmissionDenied):
            with self.paid():self.post();self.cap=(480,'changed');self.post()
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)

    def test_missing_account_and_policy(self):
        with _fenced(lambda:None) as fence:
            for kwargs in ({},{'account':'1'},{'policy':POLICY.copy()},{'account':'1','policy':{**POLICY,'digest':'other'}}):
                with self.assertRaises(AdmissionDenied):
                    with scope('paid_academic',MODEL,fence=fence,authorize=lambda:True,maximum=3,**kwargs):pass
        self.assertFalse(self.rows)

    def test_revoked_authority_no_reservation_or_output(self):
        self.authorized=False
        with self.assertRaises(AdmissionDenied):
            with self.paid():pass
        self.assertFalse(self.rows)
        self.authorized=True
        with self.assertRaises(AdmissionDenied):
            with self.paid():self.post();self.authorized=False
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)

    def test_no_inference_in_rollbackable_transaction(self):
        self.auto=False
        with self.assertRaises(ValueError):
            with self.paid():pass
        with self.assertRaises(ValueError):
            with self.discovery():pass
        self.assertTrue(all(k==gateway.MODEL_SLOT_KEY and v.window==0 and v.reserved_bytes==0 for k,v in self.rows.items()));self.assertFalse(self.history)

    def test_new_day_and_regressed_clock(self):
        with self.paid():self.post()
        self.now=NOW+timedelta(days=1)
        with self.paid():self.post()
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        self.now=NOW
        with self.assertRaises(ValueError):
            with self.paid('3'):pass

    def test_context_output_and_payload_boundary(self):
        good=json.loads(model_body())
        with self.paid(maximum=1):
            for payload in ({**good,'options':{**good['options'],'num_ctx':4097}},{**good,'options':{**good['options'],'num_predict':451}},{**good,'prompt':'x'*10001},{**good,'tools':[]},{**good,'stream':True},{**good,'format':'text'}):
                with self.assertRaises(AdmissionDenied):authorize_transport('POST','/api/generate',json.dumps(payload))
            self.post()
            with self.assertRaises(AdmissionDenied):self.post()

    def test_shared_model_slot_is_cross_request_expiring_and_stale_release_safe(self):
        token=gateway._acquire_model_slot()
        row=self.rows[gateway.MODEL_SLOT_KEY]
        self.assertGreater(row.window,int(self.now.timestamp()))
        self.assertEqual(row.reserved_bytes,token)
        with self.assertRaises(AdmissionDenied):gateway._acquire_model_slot()
        row=self.rows[gateway.MODEL_SLOT_KEY]
        self.now=NOW+timedelta(seconds=gateway.MODEL_SLOT_LEASE_SECONDS+1)
        next_token=gateway._acquire_model_slot()
        self.assertNotEqual(token,next_token)
        gateway._release_model_slot(token)
        self.assertEqual(row.reserved_bytes,next_token)
        gateway._release_model_slot(next_token)
        self.assertEqual((row.window,row.reserved_bytes),(0,0))

    def test_no_worker_principal_no_global_reservation(self):
        with _fenced(lambda:None) as fence:
            with self.assertRaises(AdmissionDenied):
                with scope('career_discovery',MODEL,fence=fence,authorize=lambda:True,maximum=3,policy=POLICY.copy()):pass
        self.assertFalse(self.rows)

    def test_staging_separate_and_only_disabled(self):
        with _fenced(lambda:None) as fence:
            with patch.dict(os.environ,{'CW_ACADEMIC_LOCAL_AI_R90':'1'}):
                with self.assertRaises(AdmissionDenied):
                    with scope('staging_benchmark',MODEL,fence=fence,authorize=lambda:True,maximum=1):pass
            with patch.dict(os.environ,{'CW_ACADEMIC_LOCAL_AI_R90':'0'}):
                with self.assertRaises(AdmissionDenied):
                    with scope('staging_benchmark',MODEL,fence=fence,authorize=lambda:os.environ.get('CW_ACADEMIC_LOCAL_AI_R90')=='0',maximum=1):self.post()
                with staging_benchmark_principal():
                    with scope('staging_benchmark',MODEL,fence=fence,authorize=lambda:os.environ.get('CW_ACADEMIC_LOCAL_AI_R90')=='0',maximum=1):self.post(MODEL)
        self.assertTrue(all(k==gateway.MODEL_SLOT_KEY and v.window==0 and v.reserved_bytes==0 for k,v in self.rows.items()));self.assertFalse(self.history)

class Evidence(unittest.TestCase):
    def test_reviewed_capacity_real_file_boundary(self):
        from cwic.inference_budget_r158 import capacity
        mod=ModuleType('django.utils');mod.timezone=SimpleNamespace(now=lambda:NOW)
        good={'version':1,'owner_reviewed':True,'model_digest':POLICY['digest'],'acceptance_sha256':POLICY['evidence_sha256'],'safe_daily_seconds':7200,'expires_at':'2026-12-20T00:00:00+00:00'}
        with tempfile.TemporaryDirectory() as d,patch.dict(sys.modules,{'django.utils':mod}),patch('cwic.capacity_m27b.current',return_value=(0,DEFAULT)),patch.dict(os.environ,{'CW_MODEL_COMPUTE_ACCEPTANCE_R158':str(Path(d)/'capacity.json')},clear=False):
            path=Path(d)/'capacity.json'
            with self.assertRaises(ValueError):capacity(POLICY)
            path.write_text(json.dumps(good));self.assertEqual(capacity(POLICY)[0],7200)
            for changes in ({'owner_reviewed':False},{'model_digest':'x'},{'safe_daily_seconds':86401},{'expires_at':'2026-12-10T00:00:00+00:00'}):
                path.write_text(json.dumps({**good,**changes}))
                with self.assertRaises(ValueError):capacity(POLICY)

    def test_complete_consumer_inventory_and_restricted_free_lane(self):
        backend=ROOT/'backend';mobile=ROOT/'mobile/lib';production=[]
        for path in backend.rglob('*.py'):
            if path.name.startswith('test_'):continue
            text=path.read_text(encoding='utf-8-sig')
            if "'/api/generate'" in text:production.append(path.relative_to(backend).as_posix())
        self.assertEqual(set(production),{'cwic/academic_generation_r90.py','cwic/semantic_safety_r131.py','cwic/inference_gateway_r136.py','cwic/career_ai_r139.py','cwic/vision_generation_r187.py','cwic/replacement_benchmark_r187.py'})
        self.assertEqual([p.relative_to(mobile).as_posix() for p in mobile.rglob('*.dart') if 'academic/assistant/generate' in p.read_text()],['services/auth_api.dart'])
        api=(backend/'cwic/academic_assistant_views_r90.py').read_text();web=(backend/'accounts/generation_web_r158.py').read_text();worker=(backend/'cwic/career_ai_r139.py').read_text()
        self.assertIn("request_id=require_request_id(request.headers.get('Idempotency-Key'))",api)
        self.assertIn("request_id=require_request_id(request.headers.get('Idempotency-Key'))",web)
        self.assertIn('return capacity(policy)',worker)
        for token in ('generation_owner(request.user,origin)','constant_time_compare','@csrf_protect','decode_request(request)','Idempotency-Key'):self.assertIn(token,web)
        self.assertIn("scope(lane,policy['model']",api)
        gateway_source=(backend/'cwic/inference_gateway_r136.py').read_text()
        budget_source=(backend/'cwic/inference_budget_r158.py').read_text()
        self.assertIn('def reserve_student_inference(',budget_source)
        benchmark_source=(backend/'cwic/replacement_benchmark_r187.py').read_text()
        self.assertIn('OLLAMA_NO_CLOUD',benchmark_source)
        self.assertIn('not _STAGING_BENCHMARK.get()',gateway_source)
        staging_refs={p.relative_to(backend).as_posix() for p in backend.rglob('*.py') if not p.name.startswith('test_') and 'staging_benchmark_principal' in p.read_text()}
        self.assertEqual(staging_refs,{'cwic/inference_gateway_r136.py'})
        reservation=budget_source[budget_source.index('def reserve_student_inference('):]
        self.assertLess(reservation.index('paid_demand_locked(now)'),reservation.index('_reserve_global_locked(safe,lane)'))
        scope_source=gateway_source[gateway_source.index('def scope('):]
        self.assertLess(scope_source.index('paid_demand()'),scope_source.index('_acquire_model_slot()'))
        from cwic.feature_gateway_r158 import generation_features,GENERATION_REQUIREMENTS
        self.assertEqual(generation_features('assistant'),('academic_coach','study'))
        self.assertEqual(generation_features('chat'),('academic_coach','study'))
        self.assertEqual(generation_features('free_promo'),('academic_coach','study'))
        for origin in GENERATION_REQUIREMENTS:self.assertEqual(generation_features(origin),GENERATION_REQUIREMENTS[origin])
        for origin in {'unknown','discovery'}:
            with self.assertRaises(ValueError):generation_features(origin)
        router=(backend/'cwic/feature_gateway_r158.py').read_text()
        for token in ('eligible(current)','active(current)','pending_required(current,keys)','feature_allowed(state,feature,ACADEMIC_SWITCHES)',"if origin == 'free_promo':"):
            self.assertIn(token,router)
        self.assertIn("if origin == 'free_promo':\n        # R286-OWNER1: never authorize this historical adapter.\n        return None",router)
        settings=(ROOT/'backend/config/settings.py').read_text()
        self.assertIn('CW_FREE_PROMO_INFERENCE_ENABLED = os.environ.get("CW_FREE_PROMO_INFERENCE_ENABLED","0") == "1"',settings)
        self.assertIn("CW_FREE_PROMO_INFERENCE_ENABLED=0",(ROOT/'deploy048/.env.production.example').read_text())
        # Deterministic local tools never acquire a model or quota.
        from cwic.assistant_contract_r136 import deterministic,Authority,ContractDenied
        a=Authority('1','1',frozenset({'guidance'}))
        self.assertFalse(deterministic('app.guidance',{'topic':'cgpa'},a,a)['generated'])
        with self.assertRaises(ContractDenied):deterministic('unknown',{},a,a)

if __name__=='__main__':unittest.main(verbosity=2)
