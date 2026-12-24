"""Portable M42B metric and authority contract tests. Native database tests separate."""
import ast, unittest
from pathlib import Path
from campus_gigs.metrics055 import bounded_inventory, optional_meter, backlog_visibility, measured, recovery_metrics
from campus_gigs.safety036 import canonical
from campus_gigs.recruitment055j import funnel, recovery_outcomes
from campus_gigs.holds043b import summarize
ROOT=Path(__file__).resolve().parents[1]
def src(path):return (ROOT/path).read_text()
def row(pk,url,**kw):return dict(pk=pk,application_url=url,source_id=1,arrangement='remote',nigeria_eligibility_status='potential',**kw)
class Visibility(unittest.TestCase):
    def test_distinct_canonical_urls_and_join_duplicates(self):
        r=row(1,'https://example.test/jobs/a?utm_medium=paid',assessment={'student_work_r242':{'role_types':['internship','part_time'],'conflicts':[]},'dimensions':{'beginner':'supported'}},citation='digest')
        other=row(2,'https://example.test/jobs/a')
        third=row(3,'https://example.test/jobs/b');third['nigeria_eligibility_status']='unknown';third['source_id']=2
        out=bounded_inventory([r,r,other,third],canonical)
        self.assertEqual(out['ids'],[1,3]);self.assertEqual(out['duplicate_rows'],2)
        self.assertEqual(out['statuses'],{'potential':1,'unknown':1});self.assertEqual(out['arrangements'],{'remote':2});self.assertEqual(out['sources'],{'1':1,'2':1})
        self.assertEqual(out['roles']['internship'],1);self.assertEqual(out['roles']['part_time'],1);self.assertEqual(out['evidence']['student_friendly_explicit'],1);self.assertEqual(out['evidence']['stored_optional_citation'],1)
    def test_bounded_window_and_invalid_urls(self):
        rows=[row(1,'not a URL'),row(2,'https://example.test/jobs/a'),row(3,'https://example.test/jobs/b')]
        out=bounded_inventory(rows,canonical,2);self.assertEqual(out['examined'],2);self.assertEqual(out['ids'],[2]);self.assertTrue(out['truncated']);self.assertEqual(out['invalid_rows'],1)
        self.assertFalse(bounded_inventory(rows[:2],canonical,2)['truncated'])
        for value in (0,10001,True):
            with self.assertRaises(ValueError):bounded_inventory([],canonical,value)
    def test_role_evidence_unknown_conflict_and_overlap(self):
        a=row(1,'https://example.test/a',assessment={'student_work_r242':{'role_types':['internship'],'conflicts':['weekly_hours_conflict']}})
        b=row(2,'https://example.test/b',assessment={'student_work_r242':{'role_types':[],'conflicts':[],'flexibility':'unknown'}})
        c=row(3,'https://example.test/c',assessment={'student_work_r242':{'role_types':['full_time'],'conflicts':[]}})
        d=row(4,'https://example.test/d',assessment={'student_work_r242':{'role_types':['freelance','part_time'],'conflicts':[]}})
        out=bounded_inventory([a,b,c,d],canonical);self.assertEqual(out['evidence']['role_evidence_present'],2);self.assertEqual(out['evidence']['role_evidence_unknown_or_conflicting'],2);self.assertEqual(out['roles']['internship'],0);self.assertEqual(out['evidence']['student_friendly_explicit'],1)
    def test_backlog_counters_do_not_infer(self):
        x=backlog_visibility({'counters':{'scan_rows_r101':10,'selected':3,'assessed_candidates047':0,'published':0,'scan_more_r101':1,'reattempted_with_prior_attempt_24h_r243':2,'source_errors':True},'scan_cursor_r101':42})
        self.assertEqual(x['scanned'],10);self.assertEqual(x['selected'],3);self.assertEqual(x['assessed'],0);self.assertEqual(x['publication_events'],0);self.assertTrue(x['full_window']);self.assertIsNone(x['source_errors']);self.assertEqual(x['committed_cursor'],42);self.assertEqual(x['reattempted_with_prior_attempt_24h'],2)
        self.assertTrue(all(v is None for v in backlog_visibility({}).values()));self.assertIsNone(measured(-1));self.assertIsNone(measured(True))
    def test_optional_zero_disabled_unknown_distinct(self):
        x=optional_meter(False,5,5,240,120);self.assertEqual(x['configuration'],'disabled');self.assertEqual(x['reservation_count'],2);self.assertIsNone(x['actual_attempts']);self.assertIsNone(x['actual_elapsed_seconds']);self.assertIsNone(x['actual_cost'])
        self.assertEqual(optional_meter(True,5,5,0,120)['reserved_seconds'],0)
        for window,amount in [(None,None),(4,120),(6,0),(5,True),(5,-1),(5,5)]:self.assertIsNone(optional_meter(True,5,window,amount,120)['reserved_seconds'])
    def test_events_not_inventory(self):
        x=funnel({'raw':0,'published':2,'duplicate':4,'expired':3,'hold':1,'reject':0})
        self.assertEqual(x['retrieved_rows'],0);self.assertEqual(x['committed_publications'],2);self.assertEqual(x['duplicate_events'],4);self.assertEqual(x['expired_records'],3);self.assertIsNone(x['unique_source_ids']);self.assertEqual(x['rejected'],0)
        self.assertEqual(recovery_metrics({'counters':{'selected':3,'assessed_candidates047':1}})['unassessed'],2)
        self.assertEqual(recovery_outcomes([(1,'a'),(2,'a')],[1],{1:'published'})['a'],{'selected':2,'assessed':1,'published':1})
    def test_suspicious_holds_and_legacy_status(self):
        x=summarize([('auto_excluded','upfront_fee; eligibility: unknown',2),('pending','compensation_conflict; eligibility: unknown\nCW047:{}',3),('pending','legacy',1)])
        self.assertEqual(x['excluded'],2);self.assertEqual(x['evidence_hold'],3);self.assertEqual(x['unclassified'],1);self.assertEqual(x['total_records'],6)
    def test_existing_owner_and_bounded_wiring(self):
        owner=src('backend/campus_gigs/owner035.py');summary=src('backend/campus_gigs/intelligence037.py');engine=src('backend/campus_gigs/engine036.py');html=src('backend/campus_gigs/templates/campus_gigs/intelligence035.html')
        self.assertIn('@never_cache',owner);self.assertIn('@csrf_protect',owner);self.assertIn('if not request.user.is_active or not request.user.is_superuser:',owner);self.assertLess(owner.index('if not request.user.is_active'),owner.index("request.GET.get('live')"));self.assertIn('verified_audit036(dashboard=True,now=now)',owner);self.assertIn('last_attempts([x.pk for x in page.object_list])',owner)
        for text in ('[:HISTORY_LIMIT+1]','[:HOLD_LIMIT+1]','registry_rows(limit=DASHBOARD_LIMIT+1)','ResourceAdmissionR119.objects.filter(key__in='):
            self.assertIn(text,summary)
        self.assertIn('qs=publication_catalogue(now)',engine);self.assertIn("distinct()[:dashboard_limit+1]",engine);self.assertIn("Count('pk',distinct=True)",engine);self.assertIn("Count('verification036__canonical_hash',distinct=True)",engine)
        for term in ('Not measured','Verified contributing sources','lower bound','not actual inference duration','/control/workers/','Retry:','csrf_token'):
            self.assertIn(term,html)
        self.assertNotIn('{{ run.details }}',html)
    def test_read_only_and_preserved_consumers(self):
        summary=src('backend/campus_gigs/intelligence037.py');node=next(n for n in ast.parse(summary).body if isinstance(n,ast.FunctionDef) and n.name=='summary')
        writes={'create','update','save','delete','update_or_create','get_or_create','bulk_create','bulk_update'}
        self.assertFalse(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in writes and n.func.attr!='update' for n in ast.walk(node)))
        self.assertNotIn('recover(',ast.get_source_segment(summary,node));self.assertNotIn('scheduler(',ast.get_source_segment(summary,node))
        self.assertIn('reattempted_with_prior_attempt_24h_r243',src('backend/campus_gigs/recovery044.py'))
        self.assertIn('matches_selection(qs,user)',src('backend/campus_gigs/policy.py'));self.assertIn("fresh_content_state(user,'gigs',paid=True)",src('backend/campus_gigs/policy.py'))
        self.assertIn('def request_stop(',src('backend/accounts/worker_owner056y.py'));self.assertIn('/control/workers/',src('backend/cwic/templates/cwic/opportunity_dashboard056y.html'))
