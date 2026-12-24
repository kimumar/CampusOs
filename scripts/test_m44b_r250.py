import unittest, re, ast
from datetime import datetime, timezone
from pathlib import Path
from accounts.student_home_rules_r250 import today_counts
ROOT=Path(__file__).resolve().parents[1]
def text(p):return (ROOT/p).read_text()
def row(kind,payload,**kw):return dict(kind=kind,payload=payload,revision=1,deleted=False,**kw)
class HomeSummary(unittest.TestCase):
    now=datetime(2026,12,13,23,15,tzinfo=timezone.utc) # Monday in Lagos
    def test_today_only_and_lagos_midnight(self):
        self.assertEqual(today_counts([row('lecture',{'day':1}),row('lecture',{'day':7})],'lecture',self.now),1)
        tasks=[row('task',{'done':done,'due_at':due}) for done,due in [(False,'2026-12-13T23:00:00Z'),(False,'2026-12-13T22:59:59Z'),(False,'2026-12-14T23:00:00Z'),(True,'2026-12-14T10:00:00Z')]]
        self.assertEqual(today_counts(tasks,'task',self.now),1)
    def test_unknown_does_not_become_zero(self):
        for rows in ([row('lecture',{'day':1},review_required=True)],[row('lecture',{'day':True})],[row('task',{'day':1})],[row('lecture',{'day':1})]*101):self.assertIsNone(today_counts(rows,'lecture',self.now))
        self.assertEqual(today_counts([],'lecture',self.now),0)
    def test_malformed_task(self):
        self.assertIsNone(today_counts([row('task',{'done':False,'due_at':'2026-12-14T10:00:00'})],'task',self.now))
    def test_query_is_account_scoped_bounded(self):
        s=text('backend/accounts/student_web_r133.py');self.assertIn("own_query(owner,kind).filter(is_deleted=False).order_by('pk')[:MAX_RECORDS+1]",s);self.assertIn('fresh_user(owner,feature)',s)
class Integration(unittest.TestCase):
    def test_route_names_exist(self):
        urls=text('backend/config/urls.py'); names=set(re.findall(r'name\s*=\s*[\'\"]([^\'\"]+)',urls))
        for filename in ('student_home_r249','student_profile_r249','student_hub_r249','placement_card_r249'):
            template=text('backend/accounts/templates/accounts/'+filename+'.html')
            for name in re.findall(r"\{% url '([^']+)'",template):self.assertIn(name,names)
    def test_placement_single_category(self):
        hub=text('backend/accounts/templates/accounts/student_hub_r249.html');self.assertEqual(hub.count('placement_card_r249'),2);self.assertNotIn("documents' %}{% include",hub)
        p=text('backend/accounts/templates/accounts/student_profile_r249.html');self.assertLess(p.index('Subscription'),p.index('placement_card_r249'));self.assertLess(p.index('placement_card_r249'),p.index('Appearance'))
    def test_no_eager_media_or_inline_style(self):
        s=text('backend/accounts/templates/accounts/placement_card_r249.html');self.assertNotIn('<img src=',s);self.assertNotIn('style=',s);self.assertIn('data-m27b-image',s)
    def test_native_route_guards(self):
        s=text('mobile/lib/widgets/sponsor_placement_r70.dart');self.assertIn('ModalRoute.isCurrentOf(context)',s);self.assertIn('visibleHost&&accessible&&!revoked',s)
    def test_theme_not_claimed_resolved(self):
        resolved=text('backend/accounts/static/accounts/auth_theme_resolved_r250.css')
        self.assertTrue('Pending native Flutter export' in resolved or all(token in resolved for token in ('--auth-start','--auth-end','53%','data-theme=night')))
        self.assertIn('CampusTheme.authGradient(context)',text('mobile/test/m44b_theme_export_test.dart'))
