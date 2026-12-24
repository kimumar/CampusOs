"""Account-bound deterministic financial reads, not an inference or transaction service.
No provider calls, financial writes, supplied subject identifiers, bank data or raw records.
"""
from types import MappingProxyType
from .assistant_contract_r136 import ContractDenied, validate_tool

TOOLS = MappingProxyType({
    'finance.referrals.read':'referrals', 'finance.ambassador.read':'ambassador',
    'finance.commissions.read':'commissions', 'finance.profit.read':'profit',
    'finance.withdrawals.read':'withdrawals', 'finance.subscription.read':'subscription',
})
PRIVILEGED = frozenset({'commissions','profit'})


def money(n):
    if type(n) is not int:
        raise ContractDenied('Verified integer-kobo amount unavailable')
    sign = '-' if n < 0 else ''
    q,r = divmod(abs(n),100)
    return f'{sign}₦{q:,}.{r:02d}'


def stamp(value):
    return value.isoformat() if value is not None else 'not recorded'


def money_lines(row, fields):
    return [f'{label}: {money(row[key])}' for key,label in fields if key in row and row[key] is not None]


def role_state(user, now):
    from accounts.business_m09 import designated_ambassador, institution_eligible
    from accounts.models import AmbassadorAppointmentM12
    if not designated_ambassador(user):
        return None
    row=AmbassadorAppointmentM12.objects.filter(user=user,state__in=('invited','accepted','active')).select_related('user','university').first()
    if row is None:
        return None
    eligible=bool(row.state=='active' and row.service_until and row.service_until>now and institution_eligible(row))
    return (row.pk,row.state,row.role,row.service_until,eligible)


def checked_owner(user, current):
    from .chat_service_r161 import owner, authority
    if not getattr(user,'is_authenticated',False) or str(user.pk)!=current.account:
        raise ContractDenied('Account changed')
    try:
        fresh=owner(user)
        if authority(fresh)!=current or 'account' not in current.features:
            raise ContractDenied('Access changed')
        from .access056 import decisions
        if decisions(fresh).get('maintenance_mode'):
            raise ContractDenied('Account temporarily unavailable')
    except PermissionError:
        raise ContractDenied('Account unavailable') from None
    return fresh


def referrals(user):
    from accounts.models import StudentReferralAttribution, StudentCommissionM01
    from accounts.commerce_m01 import commission_status
    from accounts.personal_policy_m13 import public_terms
    from collections import defaultdict
    terms=public_terms(user)
    lines=[f"Recorded invited students: {StudentReferralAttribution.objects.filter(referrer=user).count()}",
           'Initial referral attribution recorded: '+('yes' if StudentReferralAttribution.objects.filter(user=user).exists() else 'no')]
    mode=terms.get('cash_mode')
    lines.append('Cash referral programme: '+(mode if mode in ('all','plus','disabled') else 'not confirmed'))
    totals=defaultdict(int)
    for row in StudentCommissionM01.objects.filter(referrer=user,receipt__sandbox=False).select_related('receipt').iterator(chunk_size=100):
        state=commission_status(row)
        if state in ('pending_settlement','settlement_matched_review','partial_or_full_reversal'):
            if type(row.amount_kobo) is not int or row.amount_kobo<0:raise ContractDenied('Invalid commission record')
            totals[state]+=row.amount_kobo
    for state,label in (('pending_settlement','Recorded pending settlement'),('settlement_matched_review','Recorded settlement-matched, subject to review'),('partial_or_full_reversal','Original amounts affected by reversals (not net earnings)')):
        if state in totals:lines.append(f'{label}: {money(totals[state])}')
    if not totals:lines.append('No eligible personal commission records found.')
    from accounts.withdrawals_m01 import wallet
    w=wallet(user)
    qualified=w.get('qualified_kobo'); additional=w.get('reward_ledger_qualified_kobo')
    if type(qualified) is int and type(additional) is int and 0<=additional<=qualified:
        lines.append('Verified qualified personal earnings: '+money(qualified-additional))
    else:lines.append('Verified personal earnings unavailable.')
    lines+=money_lines(w,(('pending_kobo','Pending personal earnings'),))
    lines.append('These are earnings, not an available balance. Ask for your withdrawal status for the verified wallet.')
    return lines


def ambassador(role):
    if role is None:return ['No current designation available. Open the Ambassador Centre application workflow to review eligibility.']
    _,state,name,until,eligible=role
    labels={'lead':'Lead','growth':'Growth','media':'Media','partnerships':'Partnerships','community':'Community'}
    return ['Appointment: '+state,'Role: '+labels.get(name,'Unknown'),'Active service eligibility: '+('yes' if eligible else 'no'),'Service end: '+stamp(until)]


def ledger_section(user, category):
    from accounts.financial_core_m14 import ledger_dashboard
    row=ledger_dashboard(user).get(category)
    if not row or not row.get('entries'):
        return ['No recorded '+('profit-sharing' if category=='annual_profit_share' else 'commercial commission')+' ledger entries.']
    return money_lines(row,(('accrued_kobo','Accrued'),('reversed_kobo','Reversed'),('net_kobo','Net recorded liability'),('receivable_outstanding_kobo','Outstanding recovery receivable')))


def commissions(user):
    from accounts.business_acquisition_m26a import campaign_commissions_for
    from accounts.commercial_collection_m15 import liability
    lines=['Commercial commission ledger (includes eligible campaign commissions; do not add the detail amounts to this total).']
    lines+=ledger_section(user,'commercial_commission')
    legacy=liability(user)
    lines+=['Existing commercial agreement settlement records (may overlap the ledger; do not add these totals).']+money_lines(legacy,(('booked_kobo','Recorded agreement commissions'),('reversed_kobo','Agreement commission reversals'),('outstanding_kobo','Net recorded agreement commission')))
    rows=campaign_commissions_for(user,limit=10)
    labels={'listing':'Business listing','university_ad':'University advertising','university_advertising':'University advertising'}
    for row in rows:
        product=row['product_type']; label=labels.get(product,'Campaign commission')
        lines.append(f"{label}: original {money(row['commission_kobo'])}; net {money(row['net_commission_kobo'])}; cash eligible at last ledger review: {'yes' if row['cash_eligible'] else 'no'}.")
    if rows:lines.append('At most 10 recent campaign records; no separate total is added.')
    lines.append('A recorded liability is not a payout. Consult your verified withdrawal wallet.')
    return lines


def withdrawals(user):
    from accounts.withdrawals_m01 import wallet, enabled, valid_student
    from accounts.models import StudentWithdrawalM01
    w=wallet(user)
    lines=money_lines(w,(('qualified_kobo','Verified qualified earnings (all eligible programmes)'),('pending_kobo','Pending personal settlement'),('reward_ledger_held_kobo','Held rewards'),('reserved_kobo','Reserved withdrawals'),('gross_withdrawn_kobo','Gross confirmed withdrawals'),('recovered_kobo','Recovered amounts'),('available_kobo','Available verified balance'),('minimum_payout_kobo','Minimum withdrawal'),('paid_recovery_kobo','Recovery exposure'),('reservation_shortfall_kobo','Reservation shortfall')))
    rows=list(StudentWithdrawalM01.objects.filter(referrer=user).order_by('-pk').values('state','amount_kobo','created_at')[:10])
    hold=bool(w.get('new_policy_hold') or w.get('withdrawal_hold'))
    open_request=StudentWithdrawalM01.objects.filter(referrer=user,state__in=('requested','approved')).exists()
    can=bool(enabled() and valid_student(user) and not hold and not open_request and type(w.get('available_kobo')) is int and type(w.get('minimum_payout_kobo')) is int and w['available_kobo']>=w['minimum_payout_kobo'])
    lines.append('New withdrawal currently meets displayed checks: '+('yes' if can else 'no'))
    if hold:lines.append('A financial policy or reward review is holding new withdrawals.')
    if open_request:lines.append('A withdrawal is already awaiting completion.')
    if w.get('paid_recovery_kobo',0) or w.get('reservation_shortfall_kobo',0):lines.append('Reversals or recoveries affect the available amount; review the withdrawal feature.')
    for row in rows:
        state=row['state'] if row['state'] in ('requested','approved','paid','cancelled') else 'review required'
        lines.append(f"{stamp(row['created_at'])}: {state}, {money(row['amount_kobo'])}")
    if not rows:lines.append('No withdrawal requests recorded.')
    lines.append('A cancelled request has no recorded payable transfer; individual review reasons are not exposed here. Use the authorised withdrawal workflow for actions.')
    return lines


def subscription(user,now):
    from .access056 import decisions
    from accounts.models import CommerceReceiptM01, CommerceRenewalM01
    from django.db.models import F
    from cwic.models import PaymentReversal055k
    from accounts.google_live_m01 import ACCESS_STATES
    state=decisions(user,now)
    names={'unverified':'Unverified','paid':'Paid','sponsored':'Sponsored','complimentary':'Complimentary','lifetime':'Lifetime complimentary','trial':'Trial','expired':'Expired','no_trial':'Free'}
    lines=['Current Campus Walk entitlement: '+names.get(state.get('state'),'Unavailable'), 'Plus access: '+('yes' if state.get('paid_access') else 'no'), 'Effective expiry: '+('not applicable (lifetime)' if state.get('lifetime') else stamp(state.get('expires_at')))]
    if state.get('state')=='paid':
        google=CommerceReceiptM01.objects.filter(user=user,provider='google',sandbox=False,state__in=ACCESS_STATES,googlepurchasem01__superseded_by__isnull=True,expires_at__gt=now).order_by('-expires_at','-checked_at').first()
        candidates=CommerceReceiptM01.objects.filter(user=user,provider='paystack',sandbox=False,state='verified',expires_at__gt=now,payment__user=user,payment__verified=True,payment__verified_at__isnull=False,payment__service_starts_at__lte=now,payment__service_ends_at__gt=now,payment__external_reference=F('reference'),amount_kobo=F('payment__amount_ngn')*100).select_related('payment').order_by('-payment__service_ends_at','-checked_at')[:20]
        paystack=next((r for r in candidates if not PaymentReversal055k.objects.filter(payment=r.payment).exists()),None)
        if google:
            lines+=['Recorded Google Play monthly subscription state: '+google.state,'Provider-recorded expiry: '+stamp(google.expires_at),'Last recorded provider check: '+stamp(google.checked_at)]
            if google.state=='SUBSCRIPTION_STATE_CANCELED':lines.append('Recorded as cancelled; current access may continue to expiry.')
            else:lines.append('Future renewal is not guaranteed; check Google Play for current renewal settings.')
        if paystack:
            lines+=['Verified Paystack payment plan: '+(paystack.payment.plan if paystack.payment.plan in ('monthly','quarterly') else 'unknown'),'Recorded service end: '+stamp(paystack.payment.service_ends_at),'Payment verification recorded: '+stamp(paystack.payment.verified_at),'New Paystack renewals are manual under the current policy.']
            renewal=CommerceRenewalM01.objects.filter(user=user,receipt__user=user,receipt__provider='paystack',receipt__sandbox=False).order_by('-pk').first()
            if renewal:
                state_label=renewal.state if renewal.state in ('active','cancelled','review','creating') else 'review required'
                lines+=['Recorded legacy renewal agreement: '+state_label,'Agreement last checked: '+stamp(renewal.checked_at)]
        if not google and not paystack:lines.append('No current matched live provider receipt found; renewal details unavailable.')
    lines.append('This is the recorded server snapshot, not a new provider verification or a promise of renewal.')
    return lines


def read(name,args,authority,current,*,user):
    validate_tool(name,args,authority,current)
    if name not in TOOLS:raise ContractDenied('Unknown financial read')
    from django.utils import timezone
    from accounts.policy_invalidation_m09_r33 import revision
    fresh=checked_owner(user,current)
    section=TOOLS[name]; policy=revision(); now=timezone.now()
    role=role_state(fresh,now) if section in PRIVILEGED or section=='ambassador' else None
    if section in PRIVILEGED and (role is None or not role[-1]):raise ContractDenied('Active eligible ambassador required')
    if section=='referrals':lines=referrals(fresh)
    elif section=='ambassador':lines=ambassador(role)
    elif section=='commissions':lines=commissions(fresh)
    elif section=='profit':lines=ledger_section(fresh,'annual_profit_share')+['Recorded liability, not a cash payout or projected profit.']
    elif section=='withdrawals':lines=withdrawals(fresh)
    else:lines=subscription(fresh,now)
    latest=checked_owner(fresh,current)
    if revision()!=policy:raise ContractDenied('Financial policy changed; retry')
    if section in PRIVILEGED or section=='ambassador':
        if role_state(latest,timezone.now())!=role:raise ContractDenied('Ambassador eligibility changed; retry')
    return {'kind':'financial_account_read','generated':False,'text':('Recorded account status at '+now.isoformat()+'\n'+'\n'.join(lines))[:3500]}
