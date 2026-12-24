import unittest,json
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from .structured_opportunities_m04 import structured_rows
from accounts.settlement_evidence_m01 import google_bank_matches
from accounts.sponsorship_rules_m05 import unused_refund_lines
from accounts.growth_rules_m03 import verified_focus_days

class CrossMilestoneRules(unittest.TestCase):
    def test_structured_grants_are_leads_only(self):
        base='https://school.example/funding/'
        raw=('<script type="application/ld+json">'+json.dumps({'@graph':[{'@type':'Grant','name':'University student research grant','url':'award-1'},{'@type':'Scholarship','name':'University student scholarship','url':'award-2'},{'@type':'Grant','name':'University student research grant','url':'https://evil.example/award'},{'@type':'JobPosting','name':'University student scholarship','url':'job'},{'@type':'Grant','name':'University student research grant','url':'award-1'}]})+'</script>').encode()
        rows=structured_rows(raw,base,{'school.example'});self.assertEqual({r['source_url'] for r in rows},{base+'award-1',base+'award-2'});self.assertTrue(all(r['deadline'] is None and 'Unverified' in r['evidence'] for r in rows))
    def test_structured_malformed_and_unsafe(self):
        base='https://school.example/funding/'
        self.assertEqual(structured_rows(b'<script type="application/ld+json">{bad</script>',base,{'school.example'}),[])
        raw=b'<script type="application/ld+json">{"@type":"Grant","name":"University student research grant","url":"https://school.example@evil.example/award"}</script>'
        self.assertEqual(structured_rows(raw,base,{'school.example'}),[])
    def test_bank_allocation_exact_and_chronological(self):
        now=datetime.now(timezone.utc);args=dict(bank_credit=85000,allocated_net=85000,allocation_net=25000,gross=30000,event_at=now-timedelta(days=1),bank_at=now,now=now)
        self.assertTrue(google_bank_matches(**args))
        for changes in ({'allocated_net':84000},{'bank_credit':0},{'allocation_net':31000},{'bank_at':now+timedelta(seconds=1)},{'event_at':now+timedelta(seconds=1)}):self.assertFalse(google_bank_matches(**(args|changes)))
    def test_exact_unused_return(self):
        self.assertEqual(unused_refund_lines(75000,75000,-75000),[('deferred_revenue',75000,0),('bank',0,75000)])
        for args in ((75000,75000,-74999),(75000,75000,75000),(75000,74000,-75000),(0,0,0)):
            with self.assertRaises(ValueError):unused_refund_lines(*args)
    def test_focus_overlap_future_and_duplicate_rejected(self):
        zone=ZoneInfo('Africa/Lagos');start=datetime(2026,12,6,9,tzinfo=zone);now=start+timedelta(hours=2)
        def row(i,offset,length=25,credit=25):
            t=start+timedelta(minutes=offset);return dict(id=i,started_at=t,finished_at=t+timedelta(minutes=length),study_day=t.date(),credited_minutes=credit)
        rows=[row(1,0),row(1,0),row(2,5),row(3,25),row(4,60,10),row(5,115),row(6,75,25,0)]
        self.assertEqual(verified_focus_days(rows,now=now,zone=zone),{start.date():50})
