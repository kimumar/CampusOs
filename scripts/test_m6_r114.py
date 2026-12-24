"""M6 pure and synthetic SQL regression checks, not native Django acceptance."""
import sqlite3, unittest
from contextlib import closing
from pathlib import Path
from cwic.worker_recovery_rules_r111 import classify_receipt,handler_outcome
ROOT=Path(__file__).resolve().parents[1]
class M6Portable(unittest.TestCase):
    def test_unknown_handler_not_success(self):
        for item in (None,{}, {'result':'opaque'}, {'unknown':1}):self.assertEqual(handler_outcome(item),'partial')
        self.assertEqual(handler_outcome({'status':'success','failed':2}),'partial')
        self.assertEqual(handler_outcome({'status':'success'}),'success')
    def test_digest_failure_consistent(self):
        compact,digest,status=classify_receipt({'sent':1,'invalid_object':object()})
        self.assertEqual((digest,status),(None,'partial'));self.assertEqual(compact['sent'],1)
    def test_catalogue_aggregate_sql_equivalence(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.executescript('create table job(id int, partner int, verified int); create table tag(job int, name text);')
            db.executemany('insert into job values(?,?,?)',[(1,0,1),(2,1,1),(3,0,None),(4,0,0)])
            db.executemany('insert into tag values(?,?)',[(i,n) for i in range(1,5) for n in ('a','b')])
            base=' from job join tag on tag.job=job.id'
            old=[db.execute('select count(distinct job.id)'+base+x).fetchone()[0] for x in ('',' where verified=1 and partner=0',' where verified=1 and partner=1')]
            new=db.execute('select count(distinct job.id), count(distinct job.id) filter(where verified=1 and partner=0), count(distinct job.id) filter(where verified=1 and partner=1)'+base).fetchone()
            self.assertEqual(tuple(old),new);self.assertEqual(new,(4,1,1))
    def test_reservation_aggregate_sql_equivalence(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('create table costs(state text, amount int, settled int, date text)')
            db.executemany('insert into costs values(?,?,?,?)',[('pending',100,None,None),('settled',200,220,'2026-12-01'),('settled',300,310,'2026-11-30')])
            old=(db.execute("select sum(amount) from costs where state='pending'").fetchone()[0],db.execute("select sum(settled) from costs where state='settled' and date>='2026-12-01'").fetchone()[0])
            new=db.execute("select sum(amount) filter(where state='pending'),sum(settled) filter(where state='settled' and date>='2026-12-01') from costs").fetchone()
            self.assertEqual(old,new);self.assertEqual(new,(100,220))
    def test_latest_programme_sql_equivalence(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('create table activation(id integer primary key, programme text, effective int, created int, enabled int)')
            db.executemany('insert into activation values(?,?,?,?,?)',[(1,'a',1,1,1),(2,'a',2,2,0),(3,'a',2,2,1),(4,'a',3,4,0),(5,'b',1,1,0)])
            new=dict(db.execute('select programme,id from activation a where effective<=3 and created<=3 and id=(select id from activation b where b.programme=a.programme and effective<=3 and created<=3 order by effective desc,id desc limit 1)'))
            self.assertEqual(new,{'a':3,'b':5})
    def test_budget_and_session_security_guards_preserved(self):
        s=(ROOT/'backend/accounts/provider_credit_r94.py').read_text();self.assertLess(s.index('lock_gate()'),s.index('month,day=window(now)'));self.assertIn('provider_evidence(policy, now)',s)
        s=(ROOT/'backend/accounts/infra_budget_r96.py').read_text();self.assertIn('fingerprint!=snapshot',s);self.assertIn('not owner_valid(row.owner)',s)
    def test_cooldown_exclusion_preserves_missing_json(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('create table events(id integer primary key,payload text)');db.executemany('insert into events values(?,?)',[(1,'{}'),(2,'{"state":null}'),(3,'{"state":"send_started"}'),(4,'{"state":"pre_send_cancelled"}')])
            self.assertEqual(db.execute("select id from events where id not in (select id from events where json_extract(payload,'$.state')='pre_send_cancelled') order by id").fetchall(),[(1,),(2,),(3,)])
    def test_no_private_or_protected_snapshot_cache(self):
        s=(ROOT/'mobile/lib/services/policy_refresh_m09.dart').read_text();self.assertIn('check(force:true)',s);self.assertIn('if (await currentRevision() != token)',s);self.assertIn('await (widget.readRevision ?? PolicyRefreshM09.currentRevision)()',s)
        s=(ROOT/'mobile/lib/services/cloud_sync.dart').read_text();self.assertIn('if (!_foreground || AuthApi.account == null) return;',s);self.assertIn('CloudSync.queueSync();',s)
