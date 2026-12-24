"""Portable tests for the partial R151 integrity checkpoint; not ORM or native acceptance."""
import unittest
from accounts.integrity_rules_r151 import protected,next_question,receipt_digest,required_verifications
from accounts.championship_rules_r101 import attempt_mapping, private_presentation,score

class IntegrityCheckpoint(unittest.TestCase):
    def setUp(self):
        self.base={'cash':0,'kind':'general_knowledge','mode':'individual','noncash':'Certificate'}
        self.questions=[{'id':'a','prompt':'First','options':['a','b','c','d'],'correct':1,'points':4},{'id':'b','prompt':'Second','options':['1','2','3','4'],'correct':2,'points':6}]
        self.attempt={'identity':'test','transport_map':attempt_mapping(self.questions)}
        self.paper=private_presentation(self.questions,'test',self.attempt['transport_map'])
    def test_scope_cash(self):
        self.assertTrue(protected({**self.base,'cash':1}))
        self.assertTrue(protected({**self.base,'position_pools':[5,0]}))
    def test_scope_university(self):
        self.assertTrue(protected({**self.base,'kind':'battle_of_universities','mode':'university'}))
        self.assertTrue(protected(self.base,designated=True))
        self.assertTrue(protected(self.base,league=True))
        self.assertTrue(protected(self.base,qualification=True))
    def test_scope_ordinary(self):
        for mode in ('university','individual','team','department'):
            self.assertFalse(protected({**self.base,'mode':mode,'ranked':True}))
        self.assertFalse(protected(self.base,designated='true'))
    def test_one_at_a_time(self):
        current,answers,index,total=next_question(self.questions,self.attempt,[])
        self.assertEqual((index,total,answers),(0,2,{}));self.assertEqual(current,self.paper[:1]);self.assertNotIn('correct',current[0])
        r={'index':0,'question':current[0]['id'],'answer':None}
        current,answers,index,total=next_question(self.questions,self.attempt,[r]);self.assertEqual(current,self.paper[1:]);self.assertEqual(answers,{})
        current,answers,index,total=next_question(self.questions,self.attempt,[r,{'index':1,'question':current[0]['id'],'answer':None}]);self.assertEqual(current,[]);self.assertEqual(index,total)
    def test_wrong_question_and_replay(self):
        for receipts in [[{'index':0,'question':self.paper[1]['id'],'answer':None}],[{'index':1,'question':self.paper[0]['id'],'answer':None}],[{'index':0,'question':self.paper[0]['id'],'answer':-1}], [{'index':0,'question':self.paper[0]['id'],'answer':None},{'index':1,'question':self.paper[0]['id'],'answer':None}]]:
            with self.assertRaises(ValueError):next_question(self.questions,self.attempt,receipts)
    def test_recompute(self):
        by_token={v['id']:(k,v['options']) for k,v in self.attempt['transport_map'].items()}; keys={q['id']:q['correct'] for q in self.questions}
        commits=[{'index':i,'question':q['id'],'answer':by_token[q['id']][1][keys[by_token[q['id']][0]]]} for i,q in enumerate(self.paper)]
        _,answers,index,total=next_question(self.questions,self.attempt,commits);self.assertEqual(index,total);self.assertEqual(score(self.questions,answers),10)
    def test_receipt_digest_changes(self):
        a=receipt_digest(1,'q',0,10)
        self.assertNotEqual(a,receipt_digest(1,'q',0,11));self.assertNotEqual(a,receipt_digest(2,'q',0,10))
    def test_team_and_qualification_verification_set(self):
        result={'winners':['a','d'],'board':[{'positive':['a','b']},{'positive':['c','d']},{'positive':['e']}]}
        self.assertEqual(required_verifications(result),['a','b','c','d']);self.assertEqual(required_verifications(result,qualification=True),['a','b','c','d','e'])

class ReviewedFormsAndTimeout(unittest.TestCase):
    def setUp(self):
        self.config={'kind':'general_knowledge','mode':'individual','minimum':1,'maximum':10}
        self.base=[{'id':'a','prompt':'Base A','options':['a','b','c','d'],'correct':1,'points':4},{'id':'b','prompt':'Base B','options':['1','2','3','4'],'correct':2,'points':6}]
        self.alt=[{**q,'id':'other'+q['id'],'prompt':'Alternative '+q['prompt']} for q in self.base]
    def test_equivalence_and_frozen_digest(self):
        from accounts.integrity_rules_r151 import equivalent_forms,chosen_form,digest
        forms=equivalent_forms(self.base,[self.alt],self.config,600,24,0)
        self.assertEqual(forms,[self.base,self.alt])
        self.assertEqual(chosen_form(self.base,forms,{'form_index':1,'form_digest':digest(self.alt)}),self.alt)
        self.assertEqual(chosen_form(self.base,forms,{}),self.base)
        for a in ({'form_index':1,'form_digest':digest(self.base)},{'form_index':2,'form_digest':digest(self.alt)},{'form_index':True,'form_digest':digest(self.alt)},{'form_digest':digest(self.alt)}):
            with self.assertRaises(ValueError):chosen_form(self.base,forms,a)
    def test_reject_repeat_or_unequal(self):
        from accounts.integrity_rules_r151 import equivalent_forms
        unequal=[{**self.alt[0],'points':5},{**self.alt[1],'points':5}]
        bad_key=[{**self.alt[0],'correct':4},self.alt[1]]
        for bad in ([],[self.base],[unequal],[bad_key],[self.alt,self.alt],[self.alt]*4):
            with self.assertRaises(ValueError):equivalent_forms(self.base,bad,self.config,600,24,0)
    def test_timeout_preserves_only_committed_points(self):
        from accounts.integrity_rules_r151 import committed_score
        attempt={'identity':'test','transport_map':attempt_mapping(self.alt)}
        paper=private_presentation(self.alt,'test',attempt['transport_map']);first=paper[0]
        q=next(q for q in self.alt if attempt['transport_map'][q['id']]['id']==first['id'])
        answer=attempt['transport_map'][q['id']]['options'][q['correct']]
        self.assertEqual(committed_score(self.alt,attempt,[]),(0,0,2))
        self.assertEqual(committed_score(self.alt,attempt,[{'index':0,'question':first['id'],'answer':answer}]),(q['points'],1,2))
        with self.assertRaises(ValueError):committed_score(self.alt,attempt,[{'index':0,'question':paper[1]['id'],'answer':None}])


class AdvisoryAndFinalistRules(unittest.TestCase):
    def test_advisory_allowlist_and_bounds(self):
        from accounts.integrity_rules_r151 import advisory_event,advisory_signals
        def e(n,kind='hidden'):return {'event':kind,'event_id':f'{n:032x}'}
        self.assertEqual(advisory_event('hidden','0'*32),('hidden','0'*32))
        for kind,identity in [('clipboard_text','0'*32),('hidden',''),('hidden','A'*32),('hidden','0'*33)]:
            with self.assertRaises(ValueError):advisory_event(kind,identity)
        self.assertEqual(advisory_signals([]),[])
        self.assertEqual(advisory_signals([e(0),e(1)]),[])
        self.assertEqual(advisory_signals([e(0),e(1),e(2)])[0]['code'],'repeated_focus_loss')
        self.assertEqual(advisory_signals([e(0,'paste_attempt'),e(1,'paste_attempt'),e(2,'paste_attempt')])[0]['code'],'repeated_paste_attempt')
        for events in ([e(1),e(1)], [e(i) for i in range(33)]):
            with self.assertRaises(ValueError):advisory_signals(events)
    def test_pace_and_lexical_risk_are_conservative(self):
        from accounts.integrity_rules_r151 import pace_signals,distinctive_code_signature,rare_matches
        self.assertEqual(pace_signals(5,5,5,10),[])
        self.assertEqual(pace_signals(20,10,10,10),[])
        self.assertEqual(pace_signals(5,10,8,10),[])
        self.assertEqual(pace_signals(19,10,9,10)[0]['code'],'fast_high_accuracy')
        self.assertIsNone(distinctive_code_signature('print(1)'))
        long=' '.join('variable'+str(i)+' = '+str(i)+';' for i in range(30))
        self.assertEqual(distinctive_code_signature(long),distinctive_code_signature(long.replace(' ','\n')))
        self.assertEqual(rare_matches({'a':'same','b':'same'}),set())
        self.assertEqual(rare_matches({str(i):'common' for i in range(20)}),set())
        self.assertEqual(rare_matches({str(i):'same' if i<2 else str(i) for i in range(10)}),{'0','1'})
        with self.assertRaises(ValueError):rare_matches({str(i):str(i) for i in range(101)})
    def test_challenge_rubric_independence_and_no_repeat(self):
        from accounts.finalist_rules_r153 import challenge,assessment,distinct_roles
        tasks={'fresh_problem':'New problem','reasoning':'Explain each step'}
        c={'challenge':challenge('academic',tasks,['Old problem'])}
        self.assertEqual(assessment(c,{'fresh_problem':True,'reasoning':True}),'passed')
        self.assertEqual(assessment(c,{'fresh_problem':True,'reasoning':False}),'not_passed')
        for checks in ({'fresh_problem':True},{'fresh_problem':1,'reasoning':True},{'fresh_problem':True,'reasoning':True,'bonus':True}):
            with self.assertRaises(ValueError):assessment(c,checks)
        for bad in ({'fresh_problem':'Old  problem','reasoning':'Explain'},{'fresh_problem':'Same','reasoning':'same'},{'fresh_problem':'New'}):
            with self.assertRaises(ValueError):challenge('academic',bad,['old problem'])
        with self.assertRaises(ValueError):challenge('coding',tasks)
        self.assertIsNone(distinct_roles('a','b',{'student','sponsor'}))
        for pair in [('a','a'),('student','b'),('a','sponsor')]:
            with self.assertRaises(ValueError):distinct_roles(*pair,{'student','sponsor'})
    def test_case_digest_binds_every_critical_field(self):
        from accounts.finalist_rules_r153 import case_digest
        p={'campaign':'c','entrant':'u','entry':1,'configuration':2,'board_digest':'board','reviewer':'a','appeal_reviewer':'b','challenge':{'tasks':{'fresh_problem':'new'}},'review_digest':'evidence','duration_seconds':900}
        for key in p:
            self.assertNotEqual(case_digest(p),case_digest({**p,key:'tampered'}))
