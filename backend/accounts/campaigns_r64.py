"""Campaign administration over the existing audited financial core.
Append-only operational records; never create a second receipt, wallet or ledger.
All mutation paths take the existing business writer lock before reading state.
"""
from uuid import uuid4
from django.db import transaction
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, University
from .models import CampusBusinessSettings, CommercialAgreementM15, CommercialRefundM15
from .business_m09 import owner
from .campaign_rules_r64 import PLACEMENTS, CATEGORIES, text, package, campaign_window, transition, funded
from .campus_commerce_rules_r142 import KINDS as CAMPUS_PLACEMENT_KINDS, current_partner

PREFIX='business.commercial_r64.'


def lock():
    CampusBusinessSettings.current()
    CampusBusinessSettings.objects.select_for_update().get(pk=1)


def latest(kind, identity):
    return DomainEvent.objects.filter(kind=PREFIX+kind,payload__identity=identity).order_by('-pk').first()


def append(kind, identity, data, actor):
    return DomainEvent.objects.create(key='campaign-r64:'+uuid4().hex,kind=PREFIX+kind,
        payload={**data,'identity':identity,'actor':str(actor.pk)})


def require_revision(row, expected):
    if (row.pk if row else 0)!=expected:raise ValueError('Record changed. Refresh before retrying.')


def student_account(actor):
    if not actor.is_active or not actor.email_verified or actor.is_staff or actor.is_superuser:
        raise PermissionError('Verified business account required')


def partner(actor):
    return latest('partner',str(actor.pk))


@transaction.atomic
def apply_partner(actor, name, description):
    student_account(actor);lock()
    old=partner(actor)
    if old and old.payload['state']!='rejected':raise ValueError('Business account already registered')
    return append('partner',str(actor.pk),{'name':text(name,160),'description':text(description,1000),'state':'pending'},actor)


@transaction.atomic
def review_partner(actor, identity, expected, action, evidence):
    owner(actor);lock();row=latest('partner',identity);require_revision(row,expected)
    if not row:raise ValueError('Unknown partner')
    states={('pending','approve'):'approved',('pending','reject'):'rejected',('approved','suspend'):'suspended',('suspended','approve'):'approved'}
    state=states.get((row.payload['state'],action))
    if not state:raise ValueError('Invalid partner review')
    if action=='approve':
        from cwic.finance055k import source_evidence
        source_evidence(evidence)
    if action=='suspend':
        from .employer_publication_r74 import suspend_partner
        suspend_partner(identity)
    return append('partner',identity,{**row.payload,'state':state,'review_evidence':text(evidence,240)},actor)


@transaction.atomic
def publish_package(actor, identity, expected, title, kind, placement, amount, days, frequency, enabled):
    owner(actor);lock();identity=identity or uuid4().hex
    row=latest('package',identity);require_revision(row,expected)
    if type(enabled) is not bool:raise ValueError('Explicit availability required')
    terms=package(kind,placement,amount,days,frequency)
    from .listing_rules_r163 import LISTING_KINDS
    if kind in LISTING_KINDS:
        from .listing_service_r163 import current_rate
        revision,rate=current_rate()
        if any(terms[k]!=v for k,v in rate.items()):raise ValueError('Use the current shared ad/event listing rate')
        terms['listing_rate_revision']=revision
    return append('package',identity,{'title':text(title,120),**terms,'enabled':enabled},actor)


@transaction.atomic
def set_category(actor, kind, expected, enabled):
    owner(actor);lock()
    if kind not in PLACEMENTS or type(enabled) is not bool:raise ValueError('Invalid category control')
    from .group_f_r75 import activation_ready
    if enabled and not activation_ready():raise ValueError('Group F commercial release evidence required')
    require_revision(latest('switch',kind),expected)
    return append('switch',kind,{'enabled':enabled},actor)


@transaction.atomic
def submit(actor, package_id, title, copy, start, end, university_id, expected_package, renewal_of=None, vacancy_id=None, draft_id=None, draft_revision=None, *, university_ids=None, university_ad=False, expected_uad_revision=None):
    student_account(actor);lock();business=partner(actor)
    if not business or business.payload['state']!='approved':raise PermissionError('Approved business required')
    row=latest('package',package_id)
    from .listing_service_r163 import package_current, draft_for_submit
    from .listing_rules_r163 import LISTING_KINDS, creative, meaningful
    if not package_current(row):raise ValueError('Package unavailable or stale listing price')
    require_revision(row,expected_package)
    terms=dict(row.payload)
    from .commercial_availability_m27c import require_sale
    require_sale(terms['kind'])
    from .university_ad_pricing_m27a import quote_for_submission, canonical_ids
    selected=canonical_ids(university_ids) if university_ids else ([university_id] if university_id else [])
    if university_id is not None and selected and university_id!=selected[0]:raise ValueError('Conflicting university selection')
    from cwic.canonical_registry_r177 import canonical
    selected=sorted({canonical(v) for v in selected})
    # An event with explicit targets has historically been a UAD product. A
    # campus-business listing keeps LC02 unless explicitly purchased as UAD.
    if type(university_ad) is not bool:raise ValueError('Explicit product selection required')
    prior=latest('campaign',renewal_of) if renewal_of else None
    is_uad=university_ad or (terms['kind']=='event' and bool(selected)) or bool(prior and prior.payload.get('university_ad_quote'))
    if is_uad and terms['kind'] not in LISTING_KINDS:raise ValueError('University ad package required')
    if not is_uad and len(selected)>1:raise ValueError('Multi-university selection requires university advertising product')
    ad_quote=quote_for_submission(selected,expected_uad_revision) if is_uad else None
    if ad_quote:
        terms.update(amount_kobo=ad_quote['amount_kobo'],days=ad_quote['days']);selected=ad_quote['university_ids']
    university_id=selected[0] if selected else None
    start,end=campaign_window(start,end,terms['days'])
    if parse_datetime(start)<timezone.now():raise ValueError('Choose a future start date')
    if university_id and not University.objects.filter(pk=university_id).exists():raise ValueError('Unknown university')
    if terms['kind']=='campus_business' and not university_id:raise ValueError('Campus business requires university targeting')
    binding={};draft=None
    if terms['kind'] in LISTING_KINDS:
        if draft_id:
            draft=draft_for_submit(actor,draft_id,draft_revision);fields=draft.payload['creative']
        else:fields=creative({'headline':title,'description':copy})
        if not meaningful(fields):raise ValueError('Meaningful listing creative required')
        title=fields.get('headline') or fields.get('business_name') or business.payload['name'];copy=fields.get('description','')
        binding={'listing_rate_revision':terms['listing_rate_revision'],'creative':fields}
        if ad_quote:binding.update(university_ad_quote=ad_quote,university_ids=ad_quote['university_ids'])
        else:
            from .business_acquisition_m26a import current_listing_policy
            commission_policy=current_listing_policy()
            if commission_policy:binding['listing_commission_policy_id']=commission_policy.pk
    elif draft_id:raise ValueError('Listing draft only applies to an ad or event')
    if terms['kind']=='employer':
        from .employer_publication_r74 import active_vacancy
        job=active_vacancy(vacancy_id,str(actor.pk))
        if not job or parse_datetime(end)>job.deadline:raise ValueError('Current independently published vacancy required')
        binding={'vacancy':vacancy_id,'job':job.pk}
    elif vacancy_id:raise ValueError('Vacancy binding only applies to recruitment')
    if renewal_of:
        prior=latest('campaign',renewal_of)
        same_account = bool(prior and prior.payload['partner']==str(actor.pk))
        same_acquisition = False
        if prior and terms['kind'] in LISTING_KINDS and (not same_account or prior.payload['university']!=(university_id or None)):
            from .business_acquisition_m26a import same_verified_business
            same_acquisition = same_verified_business(prior.payload['partner'], actor.pk)
        same_business = same_account or same_acquisition
        same_university = bool(prior and prior.payload['university']==(university_id or None))
        # A verified business identity may renew to another university without
        # losing its original ambassador attribution or resetting its sequence.
        if prior and terms['kind'] in LISTING_KINDS and same_acquisition:
            same_university = True
        if ad_quote and same_business and prior and prior.payload.get('university_ad_quote'):
            same_university = True
        if (not prior or not same_business or prior.payload['state']!='closed'
                or prior.payload['terms']['kind']!=terms['kind'] or prior.payload['terms']['placement']!=terms['placement']
                or (terms['kind']=='employer' and prior.payload.get('vacancy')!=vacancy_id)
                or not same_university or parse_datetime(start)<parse_datetime(prior.payload['ends_at'])):
            raise ValueError('Renewal must be a new reviewed term for the same verified business identity and placement')
        children=DomainEvent.objects.filter(kind=PREFIX+'campaign',payload__renewal_of=renewal_of).values_list('payload__identity',flat=True).distinct()
        if any(latest('campaign',child).payload['state']!='rejected' for child in children):raise ValueError('Renewal already proposed')
    result=append('campaign',uuid4().hex,{'renewal_of':renewal_of,'partner':str(actor.pk),'package_revision':row.pk,
        'terms':{k:terms[k] for k in ('kind','placement','amount_kobo','days','frequency')},
        'title':title[:160] if binding.get('creative') else text(title,120),'copy':copy if binding.get('creative') else text(copy,600),'starts_at':start,'ends_at':end,
        'university':university_id or None,'state':'submitted','agreement':None,**binding},actor)
    if draft:append('listing_draft',draft.payload['identity'],{**draft.payload,'submitted':True,'campaign':result.payload['identity']},actor)
    return result


def funding(data):
    """Only existing reviewed bank collections are recognized, never a promise or invoice."""
    from .campaign_finance_r65 import summary
    direct=summary(data['identity'])
    if direct:
        if data.get('agreement') or direct['total_kobo']!=data['terms']['amount_kobo']:raise ValueError('Conflicting campaign funding routes')
        if data.get('university_ad_quote') is not None:
            from .campaign_finance_r65 import contract
            from .university_ad_pricing_m27a import validate_invoice
            validate_invoice(data,contract(data['identity']).payload)
        from .campaign_checkout_r66 import provider_hold
        return (not provider_hold(data['identity']) and funded(required=direct['total_kobo'],collected=direct['collected'],refunded=direct['returned'])),direct['collected'],direct['returned']
    agreement=CommercialAgreementM15.objects.filter(pk=data.get('agreement')).select_related('lead').first()
    if not agreement:return False,0,0
    if agreement.amount_kobo!=data['terms']['amount_kobo'] or agreement.lead.category!=CATEGORIES[data['terms']['kind']]:return False,0,0
    from .commercial_advance_r66 import advance_rows,state
    from .campaign_checkout_r66 import provider_hold
    ready=not provider_hold(data['identity'])
    if data['terms']['kind']=='challenge':
        from .ambassador_prize_r68 import summary as reserve_summary
        reserve=reserve_summary(data['identity']);ready=ready and bool(reserve and reserve['funded']==reserve['cap'] and not reserve['returned'])
    if advance_rows(agreement).exists():
        advance=state(agreement)
        return ready and funded(required=agreement.amount_kobo,collected=advance['received'],refunded=advance['returned']),advance['received'],advance['returned']
    collected=agreement.settlements.aggregate(n=Sum('amount_kobo'))['n'] or 0
    refunded=CommercialRefundM15.objects.filter(settlement__agreement=agreement).aggregate(n=Sum('amount_kobo'))['n'] or 0
    return ready and funded(required=agreement.amount_kobo,collected=collected,refunded=refunded),collected,refunded


@transaction.atomic
def review_campaign(actor, identity, expected, action, agreement_id=None, reason='', contract_digest=''):
    owner(actor);lock();row=latest('campaign',identity);require_revision(row,expected)
    if not row:raise ValueError('Unknown campaign')
    data=dict(row.payload);state=transition(data['state'],action)
    if action in ('approve','resume') and data['terms']['kind']=='employer':
        from .employer_publication_r74 import require_campaign
        require_campaign(data)
    if action=='resume' and data['terms']['kind'] in CAMPUS_PLACEMENT_KINDS and not campus_partner_current(data):
        raise ValueError('Merchant or organizer approval changed; new independent campaign review required')
    if action=='approve':
        from .university_ad_pricing_m27a import require_sellable
        require_sellable(data)
        if data.get('listing_rate_revision') is not None:
            from .listing_service_r163 import validate_creative
            validate_creative(data['creative'])
        business=latest('partner',data['partner'])
        if not business or business.payload['state']!='approved':raise ValueError('Business no longer approved')
        from .models import StudentUser
        if not StudentUser.objects.filter(pk=data['partner'],is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists():raise ValueError('Business account no longer verified')
        if data['terms']['kind'] in CAMPUS_PLACEMENT_KINDS:data['partner_revision']=business.pk
        from .campaign_finance_r65 import contract
        direct=contract(identity)
        if direct:
            if agreement_id or direct.payload['proposal_revision']!=row.pk or direct.payload['partner']!=data['partner'] or direct.payload['evidence']!=contract_digest:raise ValueError('Direct signed contract conflicts with proposal')
            from cwic.finance055k import source_evidence
            source_evidence(contract_digest)
        else:
            if data.get('university_ad_quote') is not None:raise ValueError('University ad requires its immutable direct invoice')
            if not agreement_id:raise ValueError('Existing reviewed commercial agreement required')
            agreement=CommercialAgreementM15.objects.select_related('lead').get(pk=agreement_id)
            if agreement.amount_kobo!=data['terms']['amount_kobo'] or agreement.lead.category!=CATEGORIES[data['terms']['kind']] or agreement.contract_sha256!=contract_digest:raise ValueError('Agreement and campaign terms differ')
            from cwic.finance055k import source_evidence
            source_evidence(contract_digest)
            # Owner review attests that the signed contract identifies this business, creative and schedule.
            # A signed contract may not fund multiple proposals, even if a previous one is closed.
            if DomainEvent.objects.filter(kind=PREFIX+'campaign',payload__agreement=agreement_id).exclude(payload__identity=identity).exists():raise ValueError('Agreement already bound to another campaign')
            data['agreement']=agreement_id
    if action in ('approve','resume'):
        if data.get('listing_rate_revision') is not None and not data.get('published_at'):
            from .listing_rules_r163 import aware
            event_end=(data['creative'].get('event_end') or data['creative'].get('event_date')) if data['terms']['kind']=='event' else None
            if event_end and aware(event_end)<=timezone.now():raise ValueError('Event relevance has ended')
        elif parse_datetime(data['ends_at'])<=timezone.now():raise ValueError('Campaign already expired')
    result=append('campaign',identity,{**data,'state':state,'reason':text(reason,240)},actor)
    if action in ('approve','resume'):
        from .business_acquisition_m26a import process_campaign_settlement_safely, reconcile_campaign_refund_safely
        process_campaign_settlement_safely(identity)
        reconcile_campaign_refund_safely(identity)
    return result


def campus_partner_current(data,business=None):
    if business is None:business=latest('partner',data['partner'])
    first=None
    if data.get('partner_revision') is None:
        first=DomainEvent.objects.filter(kind=PREFIX+'campaign',payload__identity=data['identity'],payload__state='approved').order_by('pk').first()
    return current_partner(data,business,first)


def delivery_ready(data, now=None):
    now=now or timezone.now()
    if data['terms']['kind']=='employer':
        from .employer_publication_r74 import require_campaign
        try:require_campaign(data,now)
        except (ValueError,KeyError,TypeError):return False
    from .listing_rules_r163 import visible_period
    if data.get('university_ad_quote') is not None:
        from .university_ad_pricing_m27a import require_sellable
        require_sellable(data)
    if data['state']!='approved' or not visible_period(data,now):return False
    switch=latest('switch',data['terms']['kind']);business=latest('partner',data['partner'])
    if data['terms']['kind'] in CAMPUS_PLACEMENT_KINDS and (not business or not campus_partner_current(data,business)):return False
    from .models import StudentUser
    return bool(switch and switch.payload['enabled'] and business and business.payload['state']=='approved' and StudentUser.objects.filter(pk=data['partner'],is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists() and funding(data)[0])


def rows(kind, *, partner_id=None, limit=100):
    """Bounded current-record projection; no stale prior revision shown as current."""
    from django.db.models import OuterRef,Subquery
    q=DomainEvent.objects.filter(kind=PREFIX+kind)
    newest=q.filter(payload__identity=OuterRef('payload__identity')).order_by('-pk').values('pk')[:1]
    q=q.filter(pk=Subquery(newest))
    if partner_id is not None:q=q.filter(payload__partner=partner_id)
    return list(q.order_by('-pk')[:limit])


def campaign_summary(row):
    from .campaign_finance_r65 import summary
    from .campaign_delivery_r65 import metrics
    try:
        direct=summary(row.payload['identity']);ready,collected,refunded=funding(row.payload)
        advance=None;reserve=None
        if row.payload.get('agreement'):
            if row.payload['terms']['kind']=='challenge':
                from .ambassador_prize_r68 import summary as reserve_summary
                reserve=reserve_summary(row.payload['identity'])
            from .commercial_advance_r66 import advance_rows,state
            agreement=CommercialAgreementM15.objects.get(pk=row.payload['agreement'])
            if advance_rows(agreement).exists():
                advance=state(agreement)
        from .campaign_checkout_r66 import intent,verified,provider_hold
        from .campaign_noncash_r66 import summary as noncash_summary
        checkout_intent=intent(row.payload['identity']);checkout_started=bool(checkout_intent);checkout_verified=bool(verified(row.payload['identity']));held=provider_hold(row.payload['identity']);noncash=noncash_summary(row.payload['identity'])
        checkout_provider=checkout_intent.payload.get('provider','paystack') if checkout_intent else ''
        opay_live_state=''
        if checkout_provider=='opay':
            from .models import CommerceReceiptM01
            opay_live_state=CommerceReceiptM01.objects.filter(provider='opay',sandbox=False,reference=checkout_intent.payload['reference'],user_id=row.payload['partner'],amount_kobo=checkout_intent.payload['amount_kobo'],payment__isnull=True).values_list('state',flat=True).first() or 'review'
        eligible=delivery_ready(row.payload) if ready else False;conflict=False
    except (ValueError,KeyError,TypeError,ObjectDoesNotExist):
        direct=None;advance=None;reserve=None;checkout_started=False;checkout_verified=False;checkout_provider='';opay_live_state='';held=True;noncash=[];ready=False;collected=refunded=None;eligible=False;conflict=True
    return {'finance_conflict':conflict,'direct':direct,'advance':advance,'reserve':reserve,'checkout_started':checkout_started,'checkout_verified':checkout_verified,'checkout_provider':checkout_provider,'opay_live_state':opay_live_state,'provider_hold':held,'noncash':noncash,**metrics(row.payload['identity']),'id':row.payload['identity'],'revision':row.pk,**row.payload,'collected_kobo':collected,
        'refunded_kobo':refunded,'funded':ready,'delivery_ready':eligible}
