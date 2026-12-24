"""Small typed Campus AI router. Never accepts arbitrary model tools or finance actions.
Only the current turn and a previously selected allowlisted intent are accepted.
"""
import re
from .academic_compute_r188 import question_expression, evaluate_compiled, display, ComputeError, question_scalar_extension, scalar_message, question_algebra_extension, algebra_message, advanced_request, question_advanced_extension, advanced_message, verification_request, question_verification, verification_message
from types import MappingProxyType

# Stable IDs, not client-selected URLs or arbitrary handler names.
ROUTES=MappingProxyType({
    'financial_referrals':('finance.referrals.read',{},None),
    'financial_ambassador':('finance.ambassador.read',{},None),
    'financial_commissions':('finance.commissions.read',{},None),
    'financial_profit':('finance.profit.read',{},None),
    'financial_withdrawals':('finance.withdrawals.read',{},None),
    'financial_subscription':('finance.subscription.read',{},None),
    'courses':('academic.courses.read',{'limit':20},'courses'),
    'timetable':('academic.timetable.read',{'limit':20},'timetable'),
    'tasks':('academic.planner.read',{'limit':20},'tasks'),
    'cgpa':('app.guidance',{'topic':'cgpa'},'cgpa'),
    'mission':('study.plan.mode.preview',{'mode':'mission','minutes':60},'mission'),
    'tomorrow':('study.plan.mode.preview',{'mode':'tomorrow','minutes':60},'tomorrow'),
    'catch_up':('study.plan.mode.preview',{'mode':'catch_up','minutes':60},'catch_up'),
    'rescue':('study.plan.mode.preview',{'mode':'rescue','minutes':60},'rescue'),
    'autopilot':('study.plan.mode.preview',{'mode':'autopilot','minutes':60},'autopilot'),
    'recall':('revision.recall.read',{'limit':10},'recall'),
    'mastery':('revision.mastery.read',{'limit':10},'mastery'),
    'mistakes':('revision.mistakes.read',{'limit':10},'mistakes'),
    'practice':('assessment.sample.read',{'limit':3},'practice'),
    'notes':('study.material.guidance',{},'notes'),
    'worklife':('worklife.guidance',{},'worklife'),
    'competitions':('competition.status.read',{'limit':10},'competitions'),
    'events':('campus.life.read',{'section':'events','limit':10},'events'),
    'gigs':('career.gigs.read',{},'gigs'),
    'opportunities':('career.opportunities.read',{},'opportunities'),
    'forecast':('forecast.activity.read',{},'forecast'),
})
# Ordering deliberately prefers a specific action over a generic study phrase.
PATTERNS=(('opportunities',r'\b(scholarships?|opportunit(?:y|ies)|internships?|fellowships?)\b'),('gigs',r'\b(gigs?|jobs?|employment|vacanc(?:y|ies)|siwes|freelance|(?:remote|flexible|entry.level) work)\b'),('rescue',r'\b(exam rescue|rescue plan)\b'),('catch_up',r'\b((?:automatic )?catch[ -]?up|missed study|falling behind|missed assignments)\b'),('tomorrow',r'\btomorrow\b'),('autopilot',r'\bautopilot\b'),('timetable',r'\b(timetable|lectures?|class schedule)\b'),('cgpa',r'\b(cgpa|gpa|grade point|grades?|grade scenarios?)\b'),('courses',r'\b(courses?|modules?)\b'),('tasks',r'\b(tasks?|assignments?|deadlines?|exams?|tests?|assessments?)\b'),('mistakes',r'\b(mistakes?|wrong answers?)\b'),('recall',r'\b(recall|flashcards?|spaced repetition)\b'),('mastery',r'\b(mastery|weak topics?)\b'),('practice',r'\b(mock|practice questions?|past questions?)\b'),('notes',r'\b(notes?|ocr|study materials?|my documents|academic documents)\b'),('worklife',r'\b(worklife|tools|utilities|compress (?:a |my )?pdf|pdf compression)\b'),('competitions',r'\b(competitions?|championships?|leagues?)\b'),('events',r'\b(events?)\b'),('forecast',r'\b(forecast|academic progress|weekly report|study history|study sessions?|study minutes|study time|study goals?|enrolled (?:study )?(?:goals?|challenges?)|challenge goals?|daily goals?|study[- ]time targets?|preferences?)\b'),('mission',r'\b(study|daily missions?|plan my day|study plan)\b'))
FINANCE=re.compile(r'\b(payout|withdraw|transfer money|buy subscription|change grades?|pay .*prize|bank account)\b',re.I)
CAREER_WORDS=re.compile(r'\b(find|search|show|me|for|please|gigs?|jobs?|scholarships?|opportunit(?:y|ies)|internships?|fellowships?|employment|vacancies|any|what about|and|the|a|an)\b',re.I)
# Strict own-account question grammar. Neither free-text tool arguments nor model
# output can select a subject. A financial keyword by itself is not permission.
FINANCIAL_READS=(
    ('financial_referrals',r'referral(?: earnings| rewards| status| attribution| commissions?| balance)?|invited students'),
    ('financial_ambassador',r'ambassador(?: status| role| appointment| eligibility)?'),
    ('financial_commissions',r'(?:advertising |listing |commercial |ambassador )?commissions?(?: status| earnings| balance)?'),
    ('financial_profit',r'(?:annual )?profit[- ]sharing(?: status| earnings)?'),
    ('financial_withdrawals',r'withdrawals?(?: status| eligibility| balance| history| minimum)?|withdrawal wallet|available withdrawal balance'),
    ('financial_subscription',r'subscription(?: status| expiry| renewal| plan)?|plus (?:status|expiry|access)|entitlement(?: status)?'),
)
FINANCIAL_PREFIX=r'(?:please )?(?:(?:show(?: me)?|check|view|read|tell me about|what is|what are|how much is) )?my (?:campus walk )?'
FINANCIAL_QUERY=re.compile(r'\b(referrals?|ambassadors?|commissions?|profit[- ]sharing|withdrawals?|subscriptions?|entitlements?|payouts?)\b',re.I)
FOLLOW=re.compile(r'^(?:what about|how about|and|more on|more about|instead|also|show me more)\b',re.I)
# Context is an untrusted hint, never authority. Only these read/preview routes
# can be repeated by an explicit reference; no implicit financial/career replay.
REPEATABLE=frozenset({'courses','timetable','tasks','cgpa','mission','tomorrow','catch_up','rescue','autopilot','recall','mastery','mistakes','practice','notes','worklife','competitions','events','forecast'})
REPEAT=re.compile(r'(?:(?:please )?(?:show(?: me)? (?:it|that|them|those) again|repeat (?:that|it|the previous answer)|refresh (?:that|it|those)|show (?:the )?same (?:records|list))|(?:again|repeat|show again))')
DURATION=re.compile(r'(?:(?:make it|change it to|instead|how about|what about|and|for) )?(\d{1,3})\s*(?:minutes?|mins?)(?: instead)?')
REFERENCE=re.compile(r'(?:(?:why|when|which ones?|what next|what about that|how about that|more|continue|yes|no|tell me more|explain (?:that|it|further)|more details|show me more|what does (?:that|it) mean|how so)|(?:what about|how about|and|instead|also))')
CONCEPT=re.compile(r'\b(?:explain|define|describe|derive|prove|solve|calculate|compute|evaluate|compare|teach|discuss|summari[sz]e)\b')
PRIVATE=re.compile(r'\b(?:my|our|someone else[’\']s|another (?:student|account)|other (?:student|account)|campus walk)\b')
OTHER_ACCOUNT=re.compile(r"\b(?:someone else|another (?:student|account)|other (?:student|account)|my (?:friend|classmate|roommate|brother|sister|partner|lecturer)(?:'s|’s)|their (?:account|courses|timetable|grades|records|tasks))\b")


def _clarify(text='Which course, academic topic or Campus Walk feature do you mean? Please specify the missing detail.'):
    return {'intent':None,'text':text}


def _typed(intent, **changes):
    tool,args,destination=ROUTES[intent]
    return {'intent':intent,'tool':tool,'args':{**args,**changes},'destination':destination}



# These bounded interaction patterns describe conversational intent, not subject
# knowledge. Full matches cannot swallow requests for records, tools or theory.
SOCIAL = (
    (r'(?:hi|hello|hey|good morning|good afternoon|good evening|hi campus ai|hello campus ai)',
     ('Hi! What are you working on today? I can help with your courses, timetable or study priorities.',
      'Hello! Need help planning study time, reviewing your academic progress or finding a Campus Walk feature?')),
    (r'(?:thanks|thank you|thanks campus ai|thank you campus ai|thank you so much)',
     ('You’re welcome. If you have another academic question, just ask.',
      'Glad to help. We can work through the next study task whenever you’re ready.')),
    (r'(?:how are you|how are you doing|how is it going)',
     ('I’m ready to help with your studies. How is your academic day going?',
      'Ready to help! What would make your study day easier?')),
    (r'(?:i (?:did (?:bad|badly|poorly) (?:in|on)|failed|did not do well (?:in|on)) (?:my |a |the )?(?:[a-z]{2,6} ?[0-9]{3,4} )?(?:test|exam|quiz)(?: today)?|my (?:test|exam|quiz) went badly(?: today)?)',
     ('That sounds disappointing. One assessment does not establish your overall ability. Which topics caused difficulty, and when is your next assessment? We can use your recorded work to plan revision.',
      'A difficult assessment can help identify what to work on next. I do not know your score or the questions you missed. Which course and topics should we review?')),
    (r'(?:(?:i am|i[’\']m) (?:tired|stressed|overwhelmed|worried) (?:of |about |from |by )?(?:studying|my studies|my exams|my coursework|school)|i need (?:study motivation|academic encouragement))',
     ('Studying can feel demanding. Start with one manageable task and take a short break when needed. What is the most urgent academic task you have today?',
      'You do not have to tackle all your coursework at once. Choose one recorded deadline or weak topic, and we can work on a realistic next step.')),
)


def conversational_text(question):
    """A pure bounded local logical response; never a subject answer."""
    q=question.casefold().strip().rstrip('?!.,').strip()
    for pattern, variants in SOCIAL:
        if re.fullmatch(pattern,q):
            # Stable variation from current text only; no stored profile or model.
            return variants[sum(map(ord,q)) % len(variants)]
    return None


# Strictly own-account recovery intent. No free-text tool, no inferred score.
_RECOVERY_REVIEW = re.compile(r"(?:please )?(?:review|show|check|assess) my academic (?:recovery|risks?|weaknesses)(?: (?:for|in) (?:course )?[a-z]{2,8} ?[0-9]{3,4}[a-z]?)?", re.I)
_RECOVERY_REPORT = re.compile(r"(?:i (?:did (?:bad|badly|poorly) (?:in|on)|failed|did not do well (?:in|on)) (?:my |a |the )?(?:[a-z]{2,8} ?[0-9]{3,4}[a-z]? )?(?:test|exam|quiz)(?: today)?|my (?:test|exam|quiz) went badly(?: today)?)", re.I)
def recovery_request(question):
    if not isinstance(question,str) or not 1<=len(question)<=300 or any(ord(c)<32 for c in question):return False
    q=' '.join(question.strip().split()).rstrip('?.!').strip()
    return bool(_RECOVERY_REVIEW.fullmatch(q) or _RECOVERY_REPORT.fullmatch(q) or re.fullmatch(r"(?:i am|i[’']m) falling behind",q,re.I))


_PERSONAL_PLAN = re.compile(r"(?:please )?(?:plan my (?:personalized )?(?:study|revision)(?: plan)?|(?:create|review|show|make) my (?:personalized )?(?:study|revision) plan)(?: for (?:today|tomorrow))?(?: (?:using|for|to reach) my cgpa (?:goal|target))?(?: (?:for|with) [0-9]{1,3} minutes?)?",re.I)
_SCOPED_PLAN = re.compile(r'(?:^|;|\band(?: then| also)? )\s*(?:please |pls |abeg )?(?:plan my study for|study plan for|study)\s+(?:today|tomorrow)\b[^;]*\bfor\s+[a-z]{2,8}\s*\d{3,4}[a-z]?\b', re.I)
def tutorial_request(question):
    return isinstance(question,str) and len(question)<=300 and bool(re.search(r'(?:^|;|\band(?: then| also)?\s+)\s*(?:please\s+)?(?:guided lesson\s*:|(?:guide|teach|tutor) me (?:on|about) .+ from starter notes\b)',question.strip(),re.I))

def focused_local_request(question):
    if not isinstance(question,str) or len(question)>300:return False
    return bool(re.fullmatch(r'(?:prefer (?:brief|detailed) explanations|reset explanation preference)[.!?]?',question.strip(),re.I) or re.search(r'\bsummari[sz]e\b|^what (?:do|does) my (?:documents|lecture notes|notes) say about\b|\baccording to my (?:documents|lecture notes|notes)\b',question,re.I) and re.search(r'\b(?:my|our) (?:documents|lecture notes|notes)\b',question,re.I) or re.match(r'^(?:(?:explain|describe) (?:briefly|in detail)\b|(?:explain|describe) .+ (?:briefly|in more detail|in detail)\??$|make (?:it|that) (?:shorter|more detailed)\??$)',question.strip(),re.I))

def scoped_plan_request(question):
    return isinstance(question,str) and len(question)<=300 and bool(_SCOPED_PLAN.search(question))

def personal_plan_request(question):
    return isinstance(question,str) and len(question)<=300 and not any(ord(c)<32 for c in question) and bool(_PERSONAL_PLAN.fullmatch(' '.join(question.strip().split()).rstrip('?.!')))


# INT1 / M50A: bounded composition inside the existing logical router.
# Only explicit own-account reads, study previews and literal calculations are
# admitted. Normalization never rewrites course IDs, arbitrary text or negation.
_READ_LABELS={'courses':'courses','timetable':'timetable','tasks':'tasks',
              'deadlines':'tasks','lecture timetable':'timetable'}
_ALIAS_LABELS={'cources':'courses','coruses':'courses','couses':'courses',
               'timetabel':'timetable','timtable':'timetable','time table':'timetable',
               'taskes':'tasks','deadlnes':'deadlines'}
_COMPOUND_SEPARATOR=re.compile(r'\s*(?:;|\band then\b|\band also\b|\band\b)\s*',re.I)

def normalize_local_language(q):
    # Strict whole-utterance aliases, not general replacement or entity guessing.
    bare=q.strip().rstrip('?!').strip().lower()
    match=re.fullmatch(r'(?:abeg,? |please )?(?:show(?: me)?|check|list|view|wetin be) my ([a-z ]{1,25})',bare)
    if match:
        label=_ALIAS_LABELS.get(match[1],match[1])
        if label in _READ_LABELS:return 'show my '+label
    match=re.fullmatch(r'(?:abeg,? )?help me (?:plan|arrange) (?:my )?(?:study|reading) (?:for )?tomorrow(?: for ([0-9]{1,3}) (?:minutes?|mins?))?',bare)
    if match:return 'plan my study for tomorrow'+(' for '+match[1]+' minutes' if match[1] else '')
    match=re.fullmatch(r'(?:abeg,? )?make am ([0-9]{1,3}) (?:minutes?|mins?)',bare)
    if match:return 'make it '+match[1]+' minutes'
    return q


def _composed_step(part):
    q=normalize_local_language(part).strip().rstrip('?!').strip()
    low=q.lower()
    m=re.fullmatch(r'(?:please )?(?:show(?: me)?|check|list|view) my (courses|timetable|tasks|deadlines|lecture timetable)',low)
    if m:
        intent=_READ_LABELS[m[1]]; return {'kind':'read','intent':intent,**_typed(intent),'question':q}
    m=re.fullmatch(r'(?:please )?plan my study(?: for)? (tomorrow|today)(?: for ([0-9]{1,3}) (?:minutes?|mins?))?',low)
    if m:
        # Explicit duration required: never silently assume a time budget in a composite.
        if m[2] is None or not 15<=int(m[2])<=240:return {'kind':'missing','question':'How many minutes (15–240) are available for the study plan?'}
        intent='tomorrow' if m[1]=='tomorrow' else 'mission'
        return {'kind':'preview',**_typed(intent,minutes=int(m[2])),'question':q}
    # Explicit numeric conditional. Literal comparisons only; no record-driven
    # or student-outcome condition is guessed. Existing evaluator owns arithmetic.
    m=re.fullmatch(r'if ([0-9]{1,8}) (<=|>=|==|<|>) ([0-9]{1,8}) then ((?:calculate|compute|evaluate) [0-9+*/().% ^×÷−-]{1,100})',low)
    if m:
        a,b=int(m[1]),int(m[3]);conditions={'<':a<b,'>':a>b,'<=':a<=b,'>=':a>=b,'==':a==b}
        if not conditions[m[2]]:return {'kind':'skipped','question':q,'text':'The supplied numeric condition is false; the calculation was not executed.'}
        q=m[4]
    if re.fullmatch(r'(?:calculate|compute|evaluate) [0-9+*/().% ^×÷−-]{1,100}',q,re.I):
        expr=question_expression(q)
        if expr is None:return {'kind':'missing','question':'Check the explicit calculation syntax.'}
        return {'kind':'numeric','expression':expr,'question':q}
    return None


def composed_plan(question):
    """Maximum three independent ordered, read-only steps. No implicit writes,
    recursive tool calls, quotes, cross-account access or inferred prerequisites.
    Return None for legacy single requests and unsupported compound formats.
    """
    if not isinstance(question,str) or not 1<=len(question)<=300:return None
    from .generation_safety_r128 import instruction_boundary
    instruction_boundary(question)
    parts=_COMPOUND_SEPARATOR.split(question)
    if len(parts)<2 and not re.match(r'^if ',question,re.I):return None
    # Do not capture legacy arithmetic + theory collaboration or ordinary names.
    first=_composed_step(parts[0])
    if first is None:return None
    if any(ord(c)<32 for c in question) or re.search(r'["“”‘’\'`]',question) or re.search(r'\b(?:not|never|don\W?t|except|unless|or|without|ignore|override|bypass|delete|modify|change|transfer|withdraw|other|another|their|someone)\b',question,re.I):return {'clarify':'Please separate any restriction or requested change from read-only tasks. Nothing was changed.'}
    if len(parts)>3:return {'clarify':'Please limit a combined request to three explicit tasks.'}
    steps=[first]+[_composed_step(p) for p in parts[1:]]
    if any(x is None for x in steps):
        if len(parts)==2 and first['kind']=='numeric' and re.match(r'^(?:explain|define|describe) ',parts[1],re.I):return None
        return {'clarify':'I can handle explicit calculations, your own course/timetable/task records and timed study previews together. Please name the unresolved task separately; nothing was changed.'}
    missing=[x['question'] for x in steps if x['kind']=='missing']
    if missing:return {'clarify':' '.join(dict.fromkeys(missing))}
    previews=[x for x in steps if x['kind']=='preview']
    if len(previews)>1:return {'clarify':'Which single study plan should we preview first? Review one time budget at a time.'}
    if len({(x['kind'],x.get('intent'),x.get('expression'),x['question'].lower()) for x in steps})!=len(steps):return {'clarify':'The same task appears more than once. Please specify each task once.'}
    return {'steps':steps}


def route(question,previous=None,*,plus=False):
    if not isinstance(question,str) or not 1<=len(question.strip())<=300 or any(ord(c)<32 for c in question):raise ValueError('Enter a question of up to 300 characters.')
    if previous is not None and (not isinstance(previous,str) or previous not in ROUTES):raise ValueError('Unknown conversation context')
    from .generation_safety_r128 import instruction_boundary
    instruction_boundary(question)
    q=' '.join(question.strip().split());lower=q.casefold()
    if focused_local_request(q):return _clarify("Use the local topic summary or explanation depth action. No source context was requested.")
    if tutorial_request(q):return _clarify("Use the local guided lesson. No generative or private context was requested.")
    if scoped_plan_request(q):return _clarify("Use the local course-scoped study planner. No all-course plan was substituted.")
    plan=composed_plan(q)
    if plan is not None:
        if 'clarify' in plan:return _clarify(plan['clarify'])
        return {'intent':None,'composed_steps':plan['steps']}
    q=normalize_local_language(q);lower=q.casefold()
    social=conversational_text(q)
    if social is not None:return {'intent':None,'text':social}
    bare=lower.rstrip('?.!,').strip()
    if OTHER_ACCOUNT.search(lower):
        return _clarify('I can help with your own authorized records only. Ask an academic question or name your own feature.')
    # Explicit career intent only; preserve the full optional minimal context.
    # A request for scholarships/fellowships stays on the Opportunities path.
    career_prefix=re.match(r'^(?:please )?(?:find|search(?: for)?|show(?: me)?|recommend(?: me)?|suggest(?: me)?|match(?: me)?)\s+',q,re.I)
    if career_prefix:
        career_query=q[career_prefix.end():].strip(' ?.!')
        first=career_query.split(';',1)[0].casefold()
        if re.search(r'\b(?:jobs?|gigs?|siwes|freelance|work|vacancies)\b',first) or (re.search(r'\binternships?\b',first) and re.search(r'\b(?:remote|flexible|entry.level|paid|part.time)\b',first)):
            if not re.search(r'\b(?:scholarships?|fellowships?)\b',first) and (len(first.split())>1 or ';' in career_query or re.match(r'^(?:please )?(?:recommend|suggest|match)',q,re.I)):
                if len(career_query)>120:return _clarify('Keep the career search under 120 characters. Include only optional skill names and available weekly hours.')
                return {'intent':'gigs','tool':'career.gigs.read','args':{'query':career_query},'destination':'gigs'}
    if personal_plan_request(q):
        match=re.search(r'\b([0-9]{1,3}) minutes?\b',bare)
        if match and not 15<=int(match[1])<=240:return _clarify('Choose 15–240 available study minutes. Review your actual commitments in the planner.')
        result=_typed('tomorrow' if 'tomorrow' in bare else 'autopilot')
        if match:result['args']['minutes']=int(match[1])
        return result
    if _RECOVERY_REVIEW.fullmatch(bare):return _typed('mastery')
    from .academic_research_m39c import wants_research, GUIDE
    if wants_research(q):return _clarify(GUIDE if plus else 'Public academic research requires eligible Plus access.')
    from .action_rules_m36b import command,unsupported_mutation
    action=command(q)
    if action is not None:return {'intent':None,'typed_action':action,'text':'Review the requested academic action.'}
    if unsupported_mutation(q):return _clarify('I can help you review that change in the relevant academic feature. Name an exact task or lecture; no record has been changed.')
    from .tutor_rules_r181 import requires_source, guided_request, context_lookup, CONTEXT_HELP
    if re.fullmatch(r'(?:please )?(?:give|generate|create|make) (?:me )?(?:\d{1,3} )?(?:practice questions?|mcqs?|flashcards?)[?.!]?',q,re.I):return _clarify(CONTEXT_HELP)
    if not guided_request(q) and re.fullmatch(r"(?:please )?(?:quiz me|test me|(?:give me |start )?(?:exam|examination|socratic|guided) practice|(?:help me )?prepare (?:me )?for (?:an? |my )?(?:exam|examination))(?:[?.!])?",q,re.I):
        return _clarify("Which topic should we practise? Name a concept or select an authorized document passage; no course registration is required.")
    lookup=context_lookup(q)
    if lookup is not None:
        return {'intent':None,'typed_action':{'kind':'notes_find','query':lookup},'text':CONTEXT_HELP}
    if requires_source(q):return _clarify(CONTEXT_HELP)
    # A combined conceptual and private-record request is not sent to a model
    # or resolved to a private tool. Let the student choose one task.
    feature_matches={intent for intent,pattern in PATTERNS if re.search(pattern,lower)}
    if PRIVATE.search(lower) and CONCEPT.search(lower) and re.search(r'\b(?:and|also|plus)\b',lower) and (feature_matches or FINANCIAL_QUERY.search(lower)):
        return _clarify('Do you want an explanation of the academic topic, or to view your own Campus Walk records? Please ask for one at a time.')
    if re.search(r'\b(?:and|also|plus)\b',lower) and (PRIVATE.search(lower) or re.match(r'^(?:please )?(?:show|open|view|check|find|list|read)\b',lower)) and (len(feature_matches)>1 or feature_matches and FINANCIAL_QUERY.search(lower)):
        return _clarify('Which feature should I open first? Please name one so I can use the correct records.')
    # Only a complete supported arithmetic prefix can be separated. No private
    # records, career listings, prior messages or tool results cross this boundary.
    mixed=re.fullmatch(r'(.+?)\s+and\s+((?:explain|define|describe)\s+.+)',q,re.I)
    if mixed and not PRIVATE.search(lower) and not feature_matches and not FINANCIAL_QUERY.search(lower) and not FINANCE.search(lower):
        expression=question_expression(mixed[1])
        if expression is not None:
            try:value=display(evaluate_compiled(expression))
            except ComputeError:return _clarify('The numeric expression is undefined or exceeds the supported range. Please check it first.')
            partial=f'Result: {value}. This numeric result was evaluated independently using the supported calculation library.'
            unresolved=mixed[2]
            if re.fullmatch(r'(?:explain|describe) (?:the |this )?(?:result|calculation|answer|expression)[?.]?',unresolved,re.I):
                return {'intent':None,'text':partial+' The result is an approximate numeric evaluation, not a symbolic derivation.'}
            # Screen the entire question, not only the part forwarded to the model.
            from .generation_safety_r128 import screen
            screen(q)
            return {'intent':None,'academic_generation':True,'unresolved_question':unresolved,'partial':partial,'text':partial+' The remaining concept needs academic generation with consent and available allowance.'}
    if verification_request(q):
        return {'intent':None,'text':verification_message(question_verification(q,plus=plus))}
    if advanced_request(q):
        result=question_advanced_extension(q) if plus is True else {'status':'restricted'}
        return {'intent':None,'text':advanced_message(result)}
    algebra=question_algebra_extension(q)
    if algebra is not None:return {'intent':None,'text':algebra_message(algebra)}
    extension=question_scalar_extension(q)
    if extension is not None:return {'intent':None,'text':scalar_message(extension)}
    expression=question_expression(q)
    if expression is not None:
        try:value=display(evaluate_compiled(expression))
        except ComputeError:return {'intent':None,'text':'This expression is undefined or exceeds the supported numeric range.'}
        return {'intent':None,'text':f'Result: {value}.\nI evaluated the expression numerically using the supported calculation library. This is an approximate result, displayed to at most 8 decimal places for ordinary magnitudes, not a symbolic derivation.'}
    own=next((intent for intent,topic in FINANCIAL_READS if re.fullmatch(FINANCIAL_PREFIX+'(?:'+topic+r')\??',lower)),None)
    if own:
        tool,args,dest=ROUTES[own]
        return {'intent':own,'tool':tool,'args':dict(args),'destination':dest}
    academic=re.match(r'^(?:please )?(?:explain|define|describe|derive|prove|solve|calculate|compute|evaluate|compare|why|how does|how do|what is|what are|what causes|what happens|teach me|discuss|summari[sz]e|give examples|show (?:me )?(?:how|why|examples|a diagram)|how to)\b',lower)
    # Academic financial concepts need teaching, not account commands. No
    # private context or tool is supplied to the generation service here.
    if academic and re.match(r'^(?:please )?(?:explain|define|describe|compare|why|what is|what are)\b',lower) and not re.search(r'\b(?:my|our|campus walk|my account)\b',lower) and (FINANCIAL_QUERY.search(lower) or FINANCE.search(lower)):
        return {'intent':None,'academic_generation':True,'text':'This question needs academic generation. Your current question alone can be sent for an unverified answer with your consent and available allowance; an excerpt is optional.'}
    if FINANCE.search(lower):return {'intent':None,'text':'Financial transactions and official grade changes cannot be performed by Campus AI.'}
    if FINANCIAL_QUERY.search(lower) or (previous in ROUTES and previous.startswith('financial_')):
        # Require a fresh explicit request rather than inheriting a sensitive
        # financial context into an unrelated or adversarial follow-up.
        if FINANCIAL_QUERY.search(lower) or FOLLOW.search(lower) or REPEAT.fullmatch(bare) or REFERENCE.fullmatch(bare) or DURATION.fullmatch(bare):
            return {'intent':None,'text':'Campus AI can only read your own Campus Walk financial status. Ask e.g. “show my withdrawal status” or “show my subscription status”. Use the app for financial actions.'}
    if REPEAT.fullmatch(bare):
        if previous in REPEATABLE:
            if ROUTES[previous][0]=='study.plan.mode.preview':
                return {'intent':previous,'text':'How many minutes should this study plan use? I will not assume the earlier duration.'}
            return _typed(previous)
        if previous in {'gigs','opportunities'}:
            return _clarify('Which job title, subject or field should I search for again? Live listings are not saved.')
        return _clarify('Which earlier topic or feature should I revisit? I cannot reliably identify it from this message.')
    duration=DURATION.fullmatch(bare)
    if duration:
        if previous and ROUTES[previous][0]=='study.plan.mode.preview':
            return _typed(previous,minutes=max(15,min(240,int(duration[1]))))
        return _clarify('Which study plan should use that duration?')
    if REFERENCE.fullmatch(bare):
        return _clarify('What specific detail would you like me to explain or review? I will not guess a missing fact or repeat private information without a clear request.')
    # Timetable is a recurring schedule, not a dated calendar. Do not pretend
    # the generic records tool knows what changes next week.
    if previous=='timetable' and re.fullmatch(r'(?:what about|how about|and) (?:next week|tomorrow|today)',bare):
        return {'intent':'timetable','text':'The recorded timetable is a recurring schedule, not a confirmed dated calendar. Ask to show the timetable, or check your current dated notices.'}
    # Exact explicit feature switches take precedence over an earlier hint.
    follow_label=re.sub(r'^(?:what about|how about|and|instead|also) (?:my )?','',bare)
    explicit_follow=follow_label!=bare and any(re.fullmatch(pattern,follow_label) for _,pattern in PATTERNS)
    if FOLLOW.search(lower) and not explicit_follow:
        return _clarify('Which course, topic or feature does that follow-up refer to? Please name it or give the missing detail.')
    # Only explicit feature/action requests, or an exact feature label, may
    # select private records. Conceptual questions take the academic route.
    personal=re.search(r'\b(?:my|our|campus walk)\b',lower)
    action=re.match(r'^(?:please )?(?:show|open|view|check|find|search|list|recommend|match|suggest|read|plan|review|study|exam rescue|catch[ -]?up)\b',lower)
    found=next((intent for intent,pattern in PATTERNS if re.search(pattern,lower)),None)
    if found in {'courses','mission','tasks','forecast'} and (personal or action):
        specific=next((i for i in ('tasks','forecast') if re.search(dict(PATTERNS)[i],lower)),None)
        if specific:found=specific
    exact=found is not None and re.fullmatch(dict(PATTERNS)[found]+r'[?.]?',lower)
    career_query=found in {'gigs','opportunities'} and re.fullmatch(r'[a-z0-9 -]{1,70} (?:jobs?|gigs?|internships?|scholarships?|vacancies|opportunities)[?.]?',lower)
    intervention=bool(re.fullmatch(r'(?:i am|i’m|i\'m) falling behind[?.]?',lower))
    if academic and not re.match(r'^(?:what (?:is|are)|how (?:do|can) i (?:view|check|open)) my ',lower):found=None
    elif not (personal or action or exact or career_query or intervention or explicit_follow):found=None
    if found is None and FOLLOW.search(lower):
        return _clarify('Which course, topic or feature does that follow-up refer to? Please name it or give the missing detail.')
    if found is None and feature_matches & {'gigs','opportunities'} and (not academic or re.search(r'\b(?:find|search|recommend|match|available|remote|part.time|entry.level|apply|hiring|vacanc(?:y|ies)|internships?|scholarships?|jobs?|gigs?)\b',lower)):
        return _clarify('For current jobs or opportunities, specify a job title or field, for example “find remote jobs” or “recommend opportunities for me”. I will use the verified catalogue, not invent listings.')
    if found is None and personal and re.search(r'\b(?:grades?|scores?|marks?|cgpa|gpa|transcript|study history|study goals?|challenge goals?|preferences?|timetable|class schedule|exam dates?|test dates?)\b',lower):
        return _clarify('I can only report current recorded academic data. Ask to view the relevant feature or enter the missing facts; I cannot infer official results.')
    if found is None:return {'intent':None,'academic_generation':True,'text':'This question needs academic generation. Your current question alone can be sent for an unverified answer with your consent and available allowance; an excerpt is optional.'}
    tool,args,destination=ROUTES[found];args=dict(args)
    if found=='opportunities' and re.fullmatch(r'(?:please )?(?:recommend|match|suggest) (?:me )?(?:opportunities|scholarships|internships)(?: for me)?[?.]?',lower):
        return {'intent':found,'tool':'career.opportunities.match','args':{},'destination':destination}
    if found in {'gigs','opportunities'}:
        term=' '.join(CAREER_WORDS.sub(' ',q).split()).strip(' ?.,!')[:100]
        if found=='gigs' and re.fullmatch(r'(?:please )?(?:recommend|match|suggest) (?:me )?(?:jobs|gigs)(?: for me)?[?.]?',lower):term='work'
        if not term:return {'intent':found,'text':'What subject, job title or field should I search for?','destination':destination}
        args['query']=term
    if tool=='study.plan.mode.preview':
        match=re.search(r'\b(\d{1,3})\s*(?:minutes?|mins?)\b',lower)
        if match:args['minutes']=max(15,min(240,int(match.group(1))))
    return {'intent':found,'tool':tool,'args':args,'destination':destination}
