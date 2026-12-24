"""Portable behavioral tests for the independent M48A/B rules; ORM is staged separately."""
import ast,copy,hashlib,itertools,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.community_ambassador_rules_m48a import COMMUNITY_ROLES,validate_lifecycle
from accounts.community_training_rules_m48b import MODULES,VERSION,digest,public_module,grade
from accounts.community_credential_rules_m48b import CONSENT_DIGEST,PUBLIC_CONSENT,curriculum_digest,completed_snapshot,valid_token,check_share

class LifecycleRules(unittest.TestCase):
    def transition(self,state,action,**kw):
        args=dict(revision=4,expected_revision=4,reason='Reviewed',role='',scope='',eligible=True);args.update(kw)
        return validate_lifecycle(state,action,**args)
    def test_role_assignment_scoped_to_existing_five_roles(self):
        for role,scope in itertools.product(COMMUNITY_ROLES,['campus','department']):
            self.assertEqual(self.transition('active','assign',role=role,scope=scope),('active',role,scope))
        for role,scope in [('staff','campus'),('lead','all'),('','department'),('lead','')]:
            with self.subTest(role=role,scope=scope),self.assertRaises(ValueError):self.transition('active','assign',role=role,scope=scope)
    def test_stale_or_ineligible_changes_rejected(self):
        for kw in [{'expected_revision':3},{'expected_revision':True},{'eligible':False},{'reason':''},{'reason':'x'*241}]:
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.transition('active','assign',role='lead',scope='campus',**kw)
    def test_transition_matrix(self):
        for state,action in itertools.product(['active','suspended','withdrawn','alumni'],['clear','reinstate','alumni','close']):
            expected={('active','clear'):('active','',''),('suspended','reinstate'):('active','',''),('active','alumni'):('alumni','',''),('suspended','alumni'):('alumni','',''),('suspended','close'):('withdrawn','','')}.get((state,action))
            if expected:self.assertEqual(self.transition(state,action),expected)
            else:
                with self.subTest(state=state,action=action),self.assertRaises(ValueError):self.transition(state,action)
    def test_reinstatement_requires_current_binding_and_clears_role(self):
        with self.assertRaises(ValueError):self.transition('suspended','reinstate',eligible=False)
        with self.assertRaises(ValueError):self.transition('suspended','reinstate',role='lead',scope='campus')
        self.assertEqual(self.transition('suspended','reinstate'),('active','',''))
    def test_alumni_is_nonactive_and_terminal(self):
        self.assertEqual(self.transition('active','alumni',eligible=False),('alumni','',''))
        with self.assertRaises(ValueError):self.transition('alumni','assign',role='lead',scope='campus')

class TrainingRules(unittest.TestCase):
    def test_all_five_modules_are_bounded_and_versioned(self):
        self.assertEqual(set(MODULES),{'product','leadership','ethics','partnerships','communication'})
        self.assertEqual(len({digest(m) for m in MODULES}),5)
        for m in MODULES:
            public=public_module(m);self.assertEqual(public['version'],VERSION);self.assertEqual(public['sha256'],digest(m));self.assertEqual(len(public['lessons']),3);self.assertEqual(len(public['questions']),3)
            for q in public['questions']:self.assertEqual(set(q),{'prompt','choices'});self.assertEqual(len(q['choices']),3)
    def test_exhaustive_objective_scores_for_each_module(self):
        for m,(_,_,items) in MODULES.items():
            correct=[q[2] for q in items]
            for answers in itertools.product(range(3),repeat=3):
                score,total=grade(m,digest(m),list(answers),True)
                self.assertEqual((score,total),(sum(a==b for a,b in zip(answers,correct)),3))
                self.assertEqual(score==3,list(answers)==correct)
    def test_bad_input_never_scores(self):
        m='product';h=digest(m)
        for args in [('unknown',h,[1,0,2],True),(m,'0'*64,[1,0,2],True),(m,h,[1,0,2],False),(m,h,[1,0,2],1),(m,h,[True,0,2],True),(m,h,[1,0],True),(m,h,[1,0,2,1],True),(m,h,[1,0,3],True),(m,h,[1,-1,2],True),(m,h,{'0':1,'1':0,'2':2},True),(m,h,['1',0,2],True)]:
            with self.subTest(args=args),self.assertRaises(ValueError):grade(*args)
    def test_public_module_is_defensive_copy(self):
        a=public_module('product');a['questions'][0]['choices'][0]='tampered';a['lessons'][0]='tampered'
        b=public_module('product');self.assertNotEqual(a,b);self.assertEqual(a['sha256'],b['sha256'])

class CredentialRules(unittest.TestCase):
    def rows(self):return [{'module':m,'content_sha256':digest(m),'last_score':3,'completed_at':'2026-01-01T00:00:00Z'} for m in MODULES]
    def test_only_complete_exact_curriculum_snapshot(self):
        rows=self.rows();snapshot=completed_snapshot(list(reversed(rows)));self.assertEqual([r['id'] for r in snapshot],list(MODULES));self.assertEqual(set(snapshot[0]),{'id','title','content_sha256','completed_at'});self.assertEqual(len(curriculum_digest()),64)
        for broken in [rows[:-1],rows+[rows[0]],rows+[{**rows[0],'module':'forged'}],[{**rows[0],'last_score':2}]+rows[1:],[{**rows[0],'last_score':True}]+rows[1:],[{**rows[0],'content_sha256':'0'*64}]+rows[1:],[{**rows[0],'completed_at':None}]+rows[1:]]:
            with self.subTest(broken=broken),self.assertRaises(ValueError):completed_snapshot(broken)
    def test_consent_and_revision_revocation(self):
        self.assertEqual(CONSENT_DIGEST,hashlib.sha256(PUBLIC_CONSENT.encode()).hexdigest())
        self.assertTrue(check_share(True,CONSENT_DIGEST,False,4,4));self.assertFalse(check_share(False,'',True,4,4))
        for args in [(True,CONSENT_DIGEST,True,4,4),(True,'',False,4,4),(True,CONSENT_DIGEST,False,4,3),(True,CONSENT_DIGEST,False,4,True),(1,CONSENT_DIGEST,False,4,4),(False,CONSENT_DIGEST,False,4,4)]:
            with self.subTest(args=args),self.assertRaises(ValueError):check_share(*args)
    def test_tokens_require_192_bit_hex_shape(self):
        self.assertTrue(valid_token('a1'*24))
        for bad in [1,None,'a'*47,'a'*49,'G'*48,'a'*48+'\n','../../','A'*48]:self.assertFalse(valid_token(bad))

class SourceContracts(unittest.TestCase):
    def read(self,p):return (ROOT/p).read_text()
    def test_migrations_and_shared_routes(self):
        for p in ('backend/accounts/models.py','backend/accounts/migrations/0079_community_lifecycle_training.py','backend/accounts/migrations/0080_community_training_credential.py','backend/accounts/community_ambassador_m48a.py','backend/accounts/community_training_m48b.py','backend/accounts/community_credential_m48b.py','backend/accounts/business_views_m09.py','backend/accounts/urls.py'):
            ast.parse(self.read(p),filename=p)
        models=self.read('backend/accounts/models.py');migration=self.read('backend/accounts/migrations/0079_community_lifecycle_training.py');credential_migration=self.read('backend/accounts/migrations/0080_community_training_credential.py')
        for name in ('m48a_community_role_valid','m48a_campus_role_unique','m48a_dept_role_unique','m48b_training_version_unique','m48b_training_score_bound'):self.assertIn(name,models);self.assertIn(name,migration)
        for name in ('m48b_one_current_credential','m48b_public_consent_bound'):self.assertIn(name,models);self.assertIn(name,credential_migration)
    def test_authorization_and_no_financial_mutation(self):
        for path in ('community_ambassador_m48a.py','community_training_m48b.py','community_credential_m48b.py'):
            s=self.read('backend/accounts/'+path)
            for prohibited in ('ambassador_until','RewardLedger','AmbassadorAppointmentM12','settlement','Subscription.objects','payment.objects'):self.assertNotIn(prohibited,s)
        s=self.read('backend/accounts/business_views_m09.py');self.assertIn('financial_write(community.lifecycle',s);self.assertIn('financial_write(issue,',s);self.assertIn('financial_write(revoke,',s);self.assertIn('recruitment.apply(request.user',s)
        t=self.read('backend/accounts/community_training_m48b.py');self.assertIn('community._current_student(user,lock=True,joining=True)',t);self.assertIn('community._eligible(user,binding,cohort,row)',t);self.assertIn('if progress.completed_at:return progress',t)
        c=self.read('backend/accounts/community_credential_m48b.py');self.assertIn('membership__user=user',c);self.assertIn('secrets.token_hex(24)',c);self.assertIn('reserve_sliding(',c);self.assertIn('public_consent_at__isnull=False',c)
    def test_both_student_consumers_and_owner_controls(self):
        views=self.read('backend/accounts/business_views_m09.py');web=self.read('backend/accounts/templates/accounts/ambassador_m12.html');native=self.read('mobile/lib/screens/ambassador_m16_screen.dart');owner=self.read('backend/accounts/templates/accounts/business_m09.html')
        for a in ('community_training_submit','community_credential_share'):self.assertIn(a,views);self.assertIn(a,web);self.assertIn(a,native)
        for a in ('community_membership_lifecycle','community_training_credential_issue','community_training_credential_revoke'):self.assertIn(a,views);self.assertIn(a,owner)
        self.assertIn('community_founding_apply',native);self.assertIn('community_founding_apply',views)
        self.assertIn('answers.every((a)=>a!=null)',native);self.assertIn('if(ok==true&&mounted&&allowed)',native)
        self.assertIn('forloop.parentloop.counter0',web)

if __name__=='__main__':unittest.main()
