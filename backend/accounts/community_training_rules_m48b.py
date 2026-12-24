"""Versioned, bounded internal learning material; no financial or credential authority."""
import hashlib,json
VERSION='AMB1-training-v1'
# Each item: prompt, choices, correct index. Never send correct indices to clients.
MODULES={
 'product':('Product knowledge and onboarding',[
  'Campus Walk supports student academic organisation, study activities and career discovery. Demonstrate only features available to the student’s current account; do not promise a grade, job or unrestricted AI.',
  'Show students how to add their own course and timetable, review study plans and seek help. Let students control their account and never ask for passwords or payment verification codes.',
  'Community membership is voluntary and free. It does not grant Plus or paid ambassador status. Explain current eligibility and official help channels rather than inventing prices or benefits.'
 ],[
 ('A student asks whether joining the community unlocks Plus.', ['Promise Plus immediately','Explain that membership and Plus are separate','Ask for their password'],1),
 ('When a feature is unavailable on their account, you should:', ['Explain current access and official help','Promise it works anyway','Offer to change their login'],0),
 ('Which claim is appropriate?', ['Guaranteed first-class grades','Guaranteed employment','Tools can support study; outcomes vary'],2)]),
 'leadership':('Leadership and teamwork',[
  'Coordinate agreed campus activities, give tasks clear owners and deadlines, and ask teammates whether they can volunteer. Respect people who decline; do not make membership conditional on unpaid work.',
  'A community role is a nonfinancial designation. Work within the institution or department assigned to you; escalate cross-campus decisions to the owner. A role does not confer staff or payment authority.',
  'Keep a short activity record of approved work, constraints, and next actions. Resolve disagreement by listening to the evidence and escalating safeguarding or policy concerns rather than retaliating.'
 ],[
 ('A teammate cannot attend a voluntary activity. What is appropriate?', ['Threaten their membership','Share their private reason publicly','Reassign the agreed task without retaliation'],2),
 ('A department role authorizes:', ['Community coordination within its assigned scope','Access to student records everywhere','Approval of payments'],0),
 ('A dispute cannot be resolved within the team. Next step?', ['Hide it','Report factual concerns through authorized channels','Remove another member yourself'],1)]),
 'ethics':('Ethical marketing and privacy',[
  'Ask before contacting people or adding them to a group. Respect refusal and opt-out. Avoid scraping contacts, repeated unsolicited messages, misleading endorsements and impersonation.',
  'Use truthful descriptions and official materials. Do not exaggerate academic outcomes or earnings, claim accreditation, or present voluntary membership as a university obligation.',
  'Protect personal data. Use only consented, necessary details for authorized tasks; never distribute student lists, academic records, payment data or screenshots of private messages.'
 ],[
 ('A group administrator offers a student contact list for promotion.', ['Use it without asking','Decline unsolicited use; seek proper consent','Post it publicly'],1),
 ('A student opts out of messages. You should:', ['Respect the opt-out','Send from another number','Ask teammates to continue'],0),
 ('Which promotional statement is acceptable?', ['Guaranteed income','University-mandated membership','Free voluntary membership with published terms'],2)]),
 'partnerships':('Sales and partnership practice',[
  'Identify legitimate potential partners whose activities fit the approved Campus Walk programme. Explain the published offering and refer proposals to the official review workflow.',
  'Do not sign agreements, promise ad placement, accept money on behalf of the platform, or commit discounts, sponsorship or expenses without explicit owner authorization.',
  'Only approved qualifying settled revenue can support any applicable commercial reward under the authoritative policy. Community membership itself earns no cash; unverified leads and free registrations do not create rewards.'
 ],[
 ('A partner asks you to accept an unofficial transfer. What should you do?', ['Accept it personally','Offer a private discount','Refer them to authorized checkout and review'],2),
 ('A free registration creates:', ['No cash reward','A guaranteed commission','An automatic funding obligation'],0),
 ('A partner requests a binding sponsorship promise.', ['Sign immediately','Submit a nonbinding proposal for authorized review','Promise funds verbally'],1)]),
 'communication':('Professional communication and academic advocacy',[
  'Explain the purpose of an activity, what participants need, when it happens, and how they can opt out or ask questions. Use respectful, accessible language.',
  'For academic support, encourage students to use their own course materials, verified information and study tools. Acknowledge uncertainty and refer specialist or sensitive issues to appropriate support.',
  'Report activities accurately: distinguish invitations from attendance, observations from conclusions, and approved actions from proposals. Use aggregates or non-identifying summaries where possible.'
 ],[
 ('How should you describe uncertain attendance?', ['Invent a count','Report only verified counts and identify unknowns','Publish private attendance lists'],1),
 ('A student asks for a guaranteed exam result.', ['Explain support and uncertainty','Guarantee the result','Request their private exam account'],0),
 ('An event has not been approved. Announce it as:', ['Confirmed','Mandatory','A proposal, not a confirmed event'],2)])}

def digest(module):
    if not isinstance(module,str) or module not in MODULES:raise ValueError('Unknown training module')
    return hashlib.sha256(json.dumps([VERSION,module,MODULES[module]],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def public_module(module):
    title,lessons,items=MODULES[module]
    return {'id':module,'title':title,'version':VERSION,'sha256':digest(module),'lessons':list(lessons),'questions':[{'prompt':p,'choices':list(c)} for p,c,_ in items]}

def grade(module,content_sha256,answers,acknowledged):
    expected=digest(module)
    if content_sha256!=expected or acknowledged is not True:raise ValueError('Review the exact current lesson before submitting')
    items=MODULES[module][2]
    if not isinstance(answers,list) or len(answers)!=len(items) or any(type(a) is not int or not 0<=a<len(items[i][1]) for i,a in enumerate(answers)):raise ValueError('Submit one valid answer per question')
    return sum(a==items[i][2] for i,a in enumerate(answers)),len(items)


def context_key(kind, pk):
    if kind not in ('community','founding') or type(pk) is not int or not 1<=pk<=2**63-1:raise ValueError('Invalid training context')
    return f'{kind}:{pk}'


def founding_training_eligible(*,state,eligible,agreement_valid,accepted_at,now,active_service):
    if eligible is not True or agreement_valid is not True or accepted_at is None or accepted_at.utcoffset() is None or now.utcoffset() is None or accepted_at>now:return False
    return state=='accepted' or (state=='active' and active_service is True)


PARTNERSHIP_GUIDE_VERSION='AMB1-partnership-reference-v1'
PARTNERSHIP_GUIDE={
 'sponsorship':'Identify a legitimate sponsor, disclose the intended beneficiaries and submit the proposal for review. No student funds or sponsorship promise may be accepted personally.',
 'advertising':'Use approved advertiser acquisition and official checkout. For university-targeted advertising, UAD02 uses the applicable first settled campaign and qualifying consecutive renewal terms; never reset a counter or stack with LC02.',
 'challenge':'A challenge proposal needs approved scope, sponsor evidence and manual authorization of prizes or expenditure. A lead alone creates no reward.',
 'campus_business':'Use the approved business or event listing workflow. LC02 uses the applicable fixed initial and limited renewal terms; the same campaign cannot also earn UAD02.',
 'licensing':'Submit the rights holder, permitted use and documented commercial terms; do not promise or distribute content without permission.',
 'employer':'Verify the employer and submit the opportunity for review; no guaranteed employment, student fee or unofficial payment.',
 'renewal':'Use the original eligible relationship and explicitly settled renewal; verify current policy, prior claims and caps. No self-referral, replay, free registration, refunded or unverified payment creates an earned commission.'}

def partnership_guide():
    # Rates are owner-versioned. This is guidance, not a live financial quote.
    from .business_rules_m09 import COMMERCIAL
    if set(PARTNERSHIP_GUIDE)!=set(COMMERCIAL):raise ValueError('Partnership reference requires review')
    items=[{'category':key,'guidance':PARTNERSHIP_GUIDE[key]} for key in COMMERCIAL]
    policy='Use the owner-approved policy bound to the specific qualifying settlement. The general commercial category rate is applied to qualifying net proceeds; LC02 and UAD02 have separate fixed/renewal limits. Never quote seed rates as current, pay an unapproved reward, or combine overlapping programmes.'
    policy+=' For illustration only, the R152 LC02 seed terms were ₦2,000 first payment and ₦1,000 for each of four qualifying renewals (₦6,000 maximum). The R173 UAD02 seed terms were ₦2,000 first qualifying settlement and 25% on the next four qualifying explicit renewals, then zero. Historical contracts and newer owner-versioned terms may differ. Read the applicable terms in the existing Ambassador Centre before making any proposal.'
    witness=hashlib.sha256(json.dumps([PARTNERSHIP_GUIDE_VERSION,items,policy],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    return {'version':PARTNERSHIP_GUIDE_VERSION,'sha256':witness,'items':items,'policy':policy}
