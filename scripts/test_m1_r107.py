"""R107 source-order/route checks; not a substitute for ORM/Flutter tests."""
import ast,re,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def source(name):return (ROOT/name).read_text(encoding='utf-8')
def function(name,fn):
    return ast.get_source_segment(source(name),next(n for n in ast.walk(ast.parse(source(name))) if isinstance(n,ast.FunctionDef) and n.name==fn))

class M1SourceOrder(unittest.TestCase):
    def test_public_link_admission_before_lookup(self):
        for path,fn,lookup in [('backend/accounts/views.py','password_reset_page','_get_user(uid)'),('backend/accounts/partner_access.py','activate','StudentUser.objects.get'),('backend/accounts/web_portal.py','verify','StudentUser.objects.filter')]:
            with self.subTest(path=path):
                text=function(path,fn)
                self.assertLess(text.index('browser_admit(request'),text.index(lookup))
                self.assertIn('AuthLinkReadThrottle',text)
    def test_registration_duplicate_recheck_after_shared_lock(self):
        for path,fn in [('backend/accounts/views.py','register'),('backend/accounts/web_portal.py','join'),('backend/cwic/trust052.py','oauth')]:
            with self.subTest(path=path):
                text=function(path,fn)
                self.assertLess(text.index('CampusBusinessSettings.objects.select_for_update()'),text.index('filter(email__iexact='))
                self.assertLess(text.index('filter(email__iexact='),text.index('.create_user('))
    def test_social_registration_has_distinct_shared_admission(self):
        text=function('backend/cwic/trust052.py','oauth')
        self.assertLess(text.index('if identity:'),text.index('registration_throttle=RegisterThrottle()'))
        self.assertLess(text.index('registration_throttle.allow_request'),text.index('with transaction.atomic():'))
        self.assertIn('verified is True',text)
    def test_verification_form_has_explicit_post_endpoint(self):
        html=source('backend/accounts/templates/accounts/campus_join.html')
        self.assertRegex(html,r'''<form method="post" action="\{% url 'cw_join_verify' %\}">''')
    def test_resend_failure_does_not_select_distinct_response(self):
        s=function('backend/accounts/web_portal.py','resend_verification')
        self.assertNotIn('except Exception:return',s)
        self.assertEqual(s.count('return _render(request'),1)
    def test_read_lane_does_not_override_submission_quota(self):
        s=source('backend/accounts/auth_throttles.py')
        self.assertIn("scope = 'auth_link_read'",s)
        self.assertIn("rate = '300/hour'",s)
        self.assertIn("rate = '20/hour'",s)
