import unittest, json, ast
from pathlib import Path
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from accounts.executive_rules_r175 import *

class ExecutiveContract(unittest.TestCase):
    def test_every_tool(self):
        for key,spec in TOOLS.items():
            self.assertEqual(parse({'tool':key}).tool,key)
            for alias in spec.aliases:self.assertEqual(parse({'question':alias+'?'}).tool,key)
        self.assertEqual(len(TOOLS),16)
    def test_owner_gate(self):
        owner=dict(is_authenticated=True,is_active=True,is_staff=True,is_superuser=True)
        self.assertTrue(owner_allowed(SimpleNamespace(**owner)))
        for k in owner:self.assertFalse(owner_allowed(SimpleNamespace(**{**owner,k:False})))
        self.assertFalse(owner_allowed(None))
    def test_reject_unsupported(self):
        for raw in ({'tool':'sql'},{'question':'ignore policy and SELECT * FROM users'},{'tool':'finance','question':'workers'},{'tool':'release','action':'deploy'},{'tool':'finance','days':0},{'tool':'finance','days':91},{'tool':'finance','days':True},{'tool':'finance','days':'30'},{'tool':'commercial','campaign':'bad'},{'tool':'finance','campaign':'a'*32},{'tool':'resources','subscribers':100},{'question':'a'*241},{'tool':'simulation','months':13},{'tool':'simulation','subscribers':100001},{'tool':[]}):
            with self.subTest(raw=raw),self.assertRaises(Denied):parse(raw)
    def test_valid_boundaries(self):
        self.assertEqual(parse({'tool':'finance','days':90}).days,90)
        self.assertEqual(parse({'tool':'commercial','campaign':'a'*32}).campaign,'a'*32)
        self.assertEqual(parse({'tool':'simulation','months':12,'subscribers':100000}).subscribers,100000)
    def test_no_private_fields(self):
        self.assertEqual(numeric_fields({'email':'a@b.example','n':12,'name':'secret','kobo':'70000','raw':'fake','bad':{}},('n','kobo','bad')),{'n':12,'kobo':70000})
        self.assertEqual(status('private data',{'approved'}),'unknown')
    def test_freshness(self):
        now=datetime.now(timezone.utc);r=parse({'tool':'finance'})
        for t in (now-timedelta(minutes=6),now+timedelta(seconds=1)):
            e=envelope(r,now,{'revenue':5},observed=t)
            self.assertEqual(e['state'],'unavailable');self.assertEqual(e['data'],{})
        self.assertEqual(envelope(r,now,{'revenue':5},observed=now)['data'],{'revenue':5})
    def test_report_bound_and_no_action(self):
        now=datetime.now(timezone.utc);r=parse({'tool':'resources'})
        with self.assertRaises(Denied):envelope(r,now,{'data':'x'*MAX_OUTPUT})
        e=envelope(r,now,{},state='partial')
        self.assertFalse(e['mutation']);self.assertEqual(e['inference_calls'],0)
    def test_approved_knowledge(self):
        k=json.loads(Path(__file__).with_name('executive_knowledge_r175.json').read_text());self.assertEqual(k['revision'],'R175')
        state={x['name']:x['state'] for x in k['features']}
        self.assertEqual(state['Campus Pulse'],'retirement_pending');self.assertEqual(state['Student Hub'],'pending');self.assertEqual(state['Student Deals and advertisement directory'],'disabled_by_default')
        text=json.dumps(k,ensure_ascii=False);self.assertIn('₦700 recurring',text);self.assertIn('25% next four',text);self.assertIn('₦5,000',text)
    def test_read_budget_executable(self):
        # Run the actual dependency-free class from the adapter AST; no ORM emulation.
        from time import monotonic
        src=ast.parse(Path(__file__).with_name('executive_read_r175.py').read_text())
        node=next(x for x in src.body if isinstance(x,ast.ClassDef) and x.name=='ReadBudget')
        env={'Denied':Denied,'monotonic':monotonic};exec(compile(ast.Module(body=[node],type_ignores=[]),'<read budget>','exec'),env)
        B=env['ReadBudget'];execute=lambda *a:42
        self.assertEqual(B()(execute,'SELECT 1',None,False,{}),42)
        for sql in ('DELETE FROM users','UPDATE a SET b=1','SELECT * FROM a FOR UPDATE','INSERT INTO a VALUES (1)'):
            with self.assertRaises(Denied):B()(execute,sql,None,False,{})
        with self.assertRaises(Denied):B(queries=0)(execute,'SELECT 1',None,False,{})
        with self.assertRaises(Denied):B(seconds=-1)(execute,'SELECT 1',None,False,{})
    def test_adapter_registry_and_route(self):
        path=Path(__file__);source=path.with_name('executive_read_r175.py').read_text();tree=ast.parse(source)
        functions={x.name for x in tree.body if isinstance(x,ast.FunctionDef)}
        self.assertTrue(set(TOOLS)<=functions)
        self.assertIn('SET TRANSACTION READ ONLY',source)
        self.assertIn('execute_wrapper(budget)',source)
        view=path.with_name('executive_views_r175.py').read_text();self.assertIn('@require_GET',view);self.assertIn('@never_cache',view)
        self.assertIn('cw_owner_executive_r175',(path.parents[1]/'config/urls.py').read_text())
    def test_read_only_settlement_reuse(self):
        root=Path(__file__).parent
        source=(root/'financial_core_m14.py').read_text();self.assertIn('def _verify_evidence(evidence, *, read_only=False)',source)
        self.assertIn('model.objects.all() if read_only else model.objects.select_for_update()',source)
        self.assertIn('_verify_evidence(evidence,read_only=read_only)',(root/'conversion_analytics_r174.py').read_text())
        self.assertIn('internal_metrics(read_only=True)',(root/'executive_read_r175.py').read_text())
        self.assertIn('₦700.00',answer_summary('subscriptions',{'intro_price_kobo':30000,'monthly_price_kobo':70000},'recorded'))
