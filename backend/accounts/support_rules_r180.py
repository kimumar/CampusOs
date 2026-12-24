"""Bounded support-only intents and plain-text input; no academic inference."""
import unicodedata
import re
import hashlib
import json
from .supervision_rules_r179 import CATEGORIES
MAX_THREAD_MESSAGES=100
TOPICS={'subscription':'payment','billing':'payment','privacy':'privacy','bug':'bug','feature_help':'general','ai_availability':'ai_response','other':'general','gigs_access':'general','withdrawal':'payment','referrals':'payment','class_membership':'general','opportunities_access':'general','commissions':'payment','cgpa_help':'general','device_recovery':'privacy'}

def message(value):
    if type(value) is not str or not 10<=len(value.strip())<=1500 or any(unicodedata.category(c) in ('Cc','Cf','Cs') and c not in '\n\t' for c in value):raise ValueError('Describe the issue in 10–1500 characters')
    return value.strip()


# Only a bounded, unambiguous product topic can drive automated guidance.
# The submitted text is never a command, account selector, or model prompt.
CONTEXT_TOPICS=frozenset(('subscription','billing','gigs_access','ai_availability','withdrawal','referrals','class_membership','opportunities_access','commissions','cgpa_help'))
FEATURE_ALIASES={
    'planning':('academic planning','study plan','study planner','daily missions','catch up'),
    'notes':('smart notes','study note','my notes'),
    'timetable':('timetable','class schedule'),
    'report':('weekly academic report','weekly report','study report','study streak'),
    'circles':('study circles','study circle','collaborative study'),
}
SENSITIVE={
    'privacy':('hacked','unauthorized','unauthorised','stolen account','stolen phone','account takeover','password','verification code','private key','otp','data leak','security breach'),
    'payment':('refund','charge','charged','payment','paid','transaction','debited','transfer','withdrawal','commission','bank account','subscription','payout','paystack'),
}
CONTEXT_ALIASES={
    'subscription':('plus access','subscription status','subscription expired'),
    'billing':('paid for plus','payment failed','payment pending','charged twice','debited'),
    'gigs_access':('gigs access','access gigs','open gigs'),
    'opportunities_access':('opportunities access','access opportunities','open opportunities'),
    'ai_availability':('campus ai unavailable','ai limit','generation allowance','ai quota'),
    'class_membership':('class membership','join my class','class invitation'),
    'cgpa_help':('cgpa simulator','cgpa calculator'),
    'withdrawal':('withdrawal','withdraw my'),
    'referrals':('referral status','referral count','referral reward'),
    'commissions':('commission status','commission balance'),
}

def _words(body):
    return ' '+re.sub(r'[^a-z0-9]+',' ',unicodedata.normalize('NFKC',body).casefold()).strip()+' '

def _matches(words,aliases):
    return [key for key,terms in aliases.items() if any(' '+term+' ' in words for term in terms)]

def triage(topic,body):
    if type(topic) is not str or topic not in TOPICS:raise ValueError('Unknown support topic')
    words=_words(message(body));risk=_matches(words,SENSITIVE)
    context=_matches(words,CONTEXT_ALIASES)
    effective=topic
    if topic in ('other','feature_help') and len(context)==1:effective=context[0]
    category=TOPICS[effective]
    if 'privacy' in risk:category='privacy';effective='privacy'
    elif 'payment' in risk and category!='privacy':category='payment'
    # Only navigational/ordinary help can use the existing public reference.
    features=_matches(words,FEATURE_ALIASES)
    if effective=='other' and len(features)==1 and not risk and not context:effective='feature_help'
    feature=features[0] if effective=='feature_help' and len(features)==1 and not risk and not context else None
    trouble=any(' '+term+' ' in words for term in ('error','not working','failed','crashed','missing','lost','cannot open','can not open','does not work'))
    # Explicit topic remains the durable identity; inferred topics only read
    # the caller's current records. Sensitive or ambiguous cases get human review.
    human=bool(trouble or risk or category in ('privacy','payment') or topic in ('other','bug') or (topic=='feature_help' and not feature and effective==topic))
    return {'topic':effective,'category':category,'feature':feature,'human':human,'sensitive':bool(risk or category in ('privacy','payment'))}


def thread_fingerprint(ticket,rows):
    """Hash bounded review evidence, including in-place changes and lifecycle."""
    if len(rows)>MAX_THREAD_MESSAGES:raise ValueError('Support thread exceeds review limit')
    payload={'ticket':ticket,'rows':rows}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def case_status(resolved,escalated):
    if resolved is True:return 'closed'
    return 'human_review_requested' if escalated else 'open'


UNKNOWN='Current account evidence is unavailable or incomplete. Request human review; no account, payment or academic record has been changed.'

def help_text(topic,policy,state=None,*,feature=None,sensitive=False):
    if type(topic) is not str or topic not in TOPICS:raise ValueError('Unknown support topic')
    if not policy['automated_help']:return None
    if sensitive and TOPICS[topic] not in ('payment','privacy'):
        return 'This issue may require a private human review. Do not send passwords, verification codes, private keys or full payment credentials. No account or payment action has been taken.'
    if topic in ('subscription','billing') and type(state) is dict:
        if state.get('paid_access') is True:return 'Your account currently has Plus access. If a feature is unavailable, report the feature and error here; no new payment is needed for this investigation.'
        if state.get('paid_access') is False:return 'Your account currently does not show Plus access. If you already paid, do not pay again just to resolve this issue. Request human review of the recorded transaction.'
        return UNKNOWN
    if type(state) is dict:
        if topic in ('gigs_access','opportunities_access'):
            name='Gigs' if topic=='gigs_access' else 'Opportunities'
            if state.get('paid_access') is False:return name+' requires current Plus access. Your account does not currently show Plus. If you paid, request human review.'
            if state.get('paid_access') is not True or type(state.get(topic)) is not bool:return UNKNOWN
            return 'Your account shows current '+name+' access.' if state[topic] else 'Your Plus is active but '+name+' is restricted by current policy or required acknowledgments. Request review if the issue persists.'
        if topic=='cgpa_help':
            if type(state.get('available')) is not bool:return UNKNOWN
            return ('CGPA is available under your current access.' if state['available'] else 'CGPA is restricted by current policy.')+' Check course credit units, grading scale and entered grades in the simulator. Support cannot change official grades.'
        if topic=='commissions':
            if type(state.get('hold')) is not bool:return UNKNOWN
            return ('Financial reward review is recorded. ' if state['hold'] else '')+'Review your commission and withdrawal records. Recorded commissions are not guaranteed cash; support cannot authorize a payout.'
        if topic=='ai_availability':
            if state.get('model_ready') is False:return 'Optional generation is currently unavailable under the configured model policy. Deterministic study assistance and Chat Support remain available.'
            if state.get('model_ready') is not True:return UNKNOWN
            if state.get('enabled') is False:return 'Academic generation is not currently enabled for your account. Chat Support does not consume your academic allowance. Request human review if this is unexpected.'
            if state.get('enabled') is not True or any(type(state.get(k)) is not int or state[k]<0 for k in ('daily_remaining','monthly_remaining')):return UNKNOWN
            if state['daily_remaining']==0 or state['monthly_remaining']==0:return 'Your recorded academic generation allowance is exhausted. Chat Support does not consume it.'
            return 'Your recorded quota has remaining requests. Availability still depends on shared compute and current access.'
        if topic=='class_membership':
            if any(type(state.get(k)) is not bool for k in ('member','available','joined_group')):return UNKNOWN
            return ('Verified academic membership is recorded.' if state['member'] else 'No verified academic membership is recorded.')+(' Campus Connect is available.' if state['available'] else ' Campus Connect is restricted by current policy.')+(' A separate class group is joined.' if state['joined_group'] else '')+' Use the class workflow or request human review.'
        if topic=='referrals':
            if type(state.get('recorded')) is not int or state['recorded']<0:return UNKNOWN
            return f"Recorded invited students: {state['recorded']}. This count is not a cash balance. Review your referral records or request human review."
        if topic=='withdrawal':
            if any(type(state.get(k)) is not bool for k in ('enabled','hold','pending')):return UNKNOWN
            reasons=[]
            if not state['enabled']:reasons.append('New withdrawals are unavailable under the current policy.')
            if state['hold']:reasons.append('A recorded financial review hold applies.')
            if state['pending']:reasons.append('A withdrawal is awaiting completion.')
            reasons.append('Review the withdrawal screen for current balance, minimum and financial holds.')
            return ' '.join(reasons)+' No transfer has been initiated.'
    if topic in CONTEXT_TOPICS and topic!='ai_availability':return UNKNOWN
    if feature is not None and topic=='feature_help' and not sensitive:
        from .support_optional_r187 import reference
        return reference(feature)[0]+' Request human review if this does not answer your question.'
    if topic=='device_recovery':return 'Use the existing Trouble signing in or device recovery workflow. Never send your password, verification code, private device key or full card details. Request human review if access is still unavailable.'
    fixed={'privacy':'Do not send passwords, verification codes or private keys. Request human review for a privacy or security concern.', 'bug':'Describe the screen and error. Human support can review this report.', 'ai_response':'AI availability depends on account access, resource limits and service status. Support does not provide academic generation or bypass limits.', 'general':'Tell us which Campus Walk feature needs help. Request human assistance at any time.'}
    category=TOPICS[topic]
    return policy['templates'].get(category,fixed.get(category,'Your issue can be reviewed by human support.'))
