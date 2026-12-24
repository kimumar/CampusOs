"""Owner-reviewed monthly sponsorship. No external debit, referral or automatic refund.
Only exact NGN bank credits are supported. Approval of real agreements is separate.
"""
import re
import time
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import ValidationError, ObjectDoesNotExist
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from cwic.accounting055m import unmatched
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from cwic.models import AcademicMembership, BankMovement055m, BankStatementLine, OwnerMFA, University, RepresentativeGrant
from cwic.owner_mfa055d import verified
from cwic.services import post_journal, record_event
from .models import SponsorM05, SponsorshipAgreementM05 as Agreement, SponsoredSeatM05 as Seat, StudentUser
from .commercial_m01 import competing_subscription, pending_checkout
from .sponsorship_rules_m05 import contract_total, monthly_end, funding_lines, can_allocate, unused_refund_lines
from .withdrawals_m01 import require_owner


def enabled():
    return bool(getattr(settings,'CW_SPONSORSHIP_ENABLED',False) and not settings.DEBUG and getattr(settings,'CW_TRUST_ENABLED',False) and getattr(settings,'CW_OWNER_MFA_REQUIRED',False) and getattr(settings,'CWIC_CANDIDATE_ENABLED',False))


def require_enabled(actor):
    require_owner(actor)
    if not enabled():raise ValueError('Sponsorship activation disabled')


def reference(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}',value):raise ValueError('Invalid reference')
    return value


@transaction.atomic
def register(actor,name,ref):
    require_owner(actor)
    if not isinstance(name,str) or not 1<=len(name.strip())<=160:raise ValueError('Invalid name')
    return SponsorM05.objects.create(name=name.strip(),reference=reference(ref),created_by=actor)


@transaction.atomic
def create_agreement(actor,sponsor_id,university_id,ref,seats,unit_kobo,evidence):
    require_owner(actor);contract_total(seats,unit_kobo);reference(ref)
    check(actor,ref,timezone.now(),evidence);source_evidence(evidence)
    sponsor=SponsorM05.objects.select_for_update().get(pk=sponsor_id,active=True)
    university=University.objects.get(pk=university_id)
    row=Agreement.objects.create(sponsor=sponsor,university=university,reference=ref,seat_count=seats,unit_kobo=unit_kobo,contract_evidence=evidence,created_by=actor)
    record_event(key=f'sponsor:agreement:{row.pk}',kind='finance.sponsor_agreement_recorded',payload={'agreement':row.pk,'seats':seats,'unit_kobo':unit_kobo,'actor':str(actor.pk)})
    return row


@transaction.atomic
def fund(actor,agreement_id,statement_id,evidence):
    require_enabled(actor)
    from .commercial_collection_m15 import lock
    lock()
    row=Agreement.objects.select_for_update().get(pk=agreement_id)
    if row.state!='draft' or row.movement_id or not row.sponsor.active:raise ValueError('Agreement not fundable')
    from .invoices_m15_r12 import check_funding
    check_funding(row)
    from .sponsor_invoice_r14 import has_installments
    if has_installments(row):raise ValueError('Use installment collection for this agreement')
    # A renewal draft may be signed early, but never activate overlapping service.
    from cwic.models import DomainEvent
    renewal=DomainEvent.objects.filter(kind='finance.sponsor_renewal_draft',payload__agreement=row.pk).first()
    if renewal:
        prior=Agreement.objects.select_for_update().filter(pk=renewal.payload['previous'],sponsor_id=row.sponsor_id,university_id=row.university_id,state='active',ends_at__lte=timezone.now(),movement__isnull=False).first()
        if not prior:raise ValueError('Prior funded period must end before renewal activation')
        from .opay_sponsor_m51a import require_delivery
        require_delivery(prior)
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    check(actor,line.bank_reference,line.occurred_at,evidence);source_evidence(evidence);source_evidence(row.contract_evidence)
    if not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Bank credit already allocated')
    if line.occurred_at<row.created_at:raise ValueError('Bank credit predates the agreement')
    if evidence==row.contract_evidence:raise ValueError('Separate payment evidence required')
    if BankMovement055m.objects.filter(statement__bank_reference=line.bank_reference,kind='sponsor_funding_m05').exists():raise ValueError('Bank reference already used for sponsorship')
    from .opay_sponsor_m51a import proof
    reviewed=proof(row,line,evidence,posting=True)
    lines=reviewed[1] if reviewed is not None else funding_lines(contract_total(row.seat_count,row.unit_kobo),line.signed_kobo)
    journal=post_journal(reference=f'sponsorship-funding:{row.pk}',occurred_at=line.occurred_at,description='Owner-reviewed sponsorship advance',lines=lines)
    movement=BankMovement055m.objects.create(statement=line,journal=journal,kind='sponsor_funding_m05',evidence_sha256=evidence,reviewed_by=actor)
    row.movement=movement;row.state='active';row.starts_at=timezone.now();row.ends_at=monthly_end(row.starts_at)
    row.save(update_fields=['movement','state','starts_at','ends_at'])
    record_event(key=f'sponsor:funded:{row.pk}',kind='finance.sponsor_funded',payload={'agreement':row.pk,'movement':movement.pk,'actor':str(actor.pk)})
    return row


def project(user,now):
    """Caller holds the account lock. Never write paid or complimentary fields."""
    from .sponsored_access_r100 import funded_end
    expiry=funded_end(user,now,require_current_membership=False)
    if user.sponsored_until!=expiry:
        user.sponsored_until=expiry;user.save(update_fields=['sponsored_until'])


@transaction.atomic
def allocate(actor,agreement_id,user_id):
    require_enabled(actor)
    row=Agreement.objects.select_for_update().get(pk=agreement_id)
    from .opay_sponsor_m51a import require_delivery
    require_delivery(row)
    user=StudentUser.objects.select_for_update().get(pk=user_id)
    now=timezone.now()
    membership=AcademicMembership.objects.select_for_update().filter(user=user,verified=True,unit__university=row.university).exists()
    other=bool(user.has_complimentary_access or any(d and d>now for d in (user.paid_until,user.google_paid_until,user.sponsored_until)))
    unresolved=bool(pending_checkout(user) or competing_subscription(user,provider='paystack') or competing_subscription(user,provider='google'))
    if not can_allocate(active=bool(row.state=='active' and row.movement_id and row.sponsor.active and user.is_active),verified=user.email_verified,staff=bool(user.is_staff or user.is_superuser),scope_matches=membership,starts=row.starts_at,ends=row.ends_at,now=now,used=row.seats.count(),capacity=row.seat_count,other_access=other,unresolved=unresolved):raise ValueError('Seat unavailable or account ineligible')
    seat=Seat.objects.create(agreement=row,user=user,allocated_by=actor)
    # Projection must include the actual persisted allocation timestamp.
    project(user,seat.allocated_at)
    record_event(key=f'sponsor:seat:{seat.pk}',kind='entitlement.sponsor_seat_granted',payload={'seat':seat.pk,'agreement':row.pk,'actor':str(actor.pk)})
    return seat


@transaction.atomic
def revoke_seat(actor,seat_id):
    require_owner(actor)
    ident=Seat.objects.values_list('agreement_id',flat=True).get(pk=seat_id)
    row=Agreement.objects.select_for_update().get(pk=ident)
    seat=Seat.objects.select_for_update().get(pk=seat_id,agreement=row)
    if seat.revoked_at:return
    user=StudentUser.objects.select_for_update().filter(pk=seat.user_id).first()
    now=timezone.now();seat.revoked_at=now;seat.save(update_fields=['revoked_at'])
    if user:project(user,now)
    record_event(key=f'sponsor:seat-revoked:{seat.pk}',kind='entitlement.sponsor_seat_revoked',payload={'seat':seat.pk,'actor':str(actor.pk)})


@transaction.atomic
def revoke_agreement(actor,agreement_id):
    require_owner(actor)
    row=Agreement.objects.select_for_update().get(pk=agreement_id)
    if row.state=='revoked':return
    ids=list(row.seats.filter(revoked_at__isnull=True,user__isnull=False).values_list('user_id',flat=True))
    users=list(StudentUser.objects.select_for_update().filter(pk__in=ids).order_by('pk'))
    now=timezone.now();row.state='revoked';row.revoked_at=now;row.save(update_fields=['state','revoked_at'])
    row.seats.filter(revoked_at__isnull=True).update(revoked_at=now)
    for user in users:project(user,now)
    from .sponsor_invoice_r14 import has_installments
    record_event(key=f'sponsor:revoked:{row.pk}',kind='finance.sponsor_agreement_revoked',payload={'agreement':row.pk,'actor':str(actor.pk),'financial_review_required':bool(row.movement_id) or has_installments(row)})


@transaction.atomic
def renew_draft(actor,agreement_id,ref,seats,unit_kobo,evidence):
    """A separate signed, unfunded renewal draft; funding waits for prior period end."""
    require_owner(actor)
    previous=Agreement.objects.select_for_update().get(pk=agreement_id)
    if previous.state!='active' or not previous.movement_id or not previous.ends_at or not previous.sponsor.active or evidence==previous.contract_evidence:
        raise ValueError('Funded agreement and new signed terms required')
    from cwic.models import DomainEvent
    key=f'sponsor:renewal-draft:{previous.pk}'
    if DomainEvent.objects.filter(key=key).exists():raise ValueError('Renewal draft already recorded')
    row=create_agreement(actor,previous.sponsor_id,previous.university_id,ref,seats,unit_kobo,evidence)
    record_event(key=key,kind='finance.sponsor_renewal_draft',payload={'previous':previous.pk,'agreement':row.pk,'actor':str(actor.pk)})
    return row


@transaction.atomic
def refund_unused(actor,agreement_id,statement_id,evidence):
    """Record an already executed full bank return for a never-allocated advance.
    No transfer; partial or utilized agreements require separate adjustments.
    """
    require_enabled(actor)
    from .commercial_collection_m15 import lock
    lock()
    row=Agreement.objects.select_for_update().select_related('movement__statement').get(pk=agreement_id)
    from .opay_sponsor_m51a import block_generic_return
    block_generic_return(row)
    from .sponsor_invoice_r14 import has_installments,RETURN,returned
    from cwic.models import DomainEvent
    if has_installments(row) or DomainEvent.objects.filter(kind=RETURN,payload__agreement=row.pk).exists():raise ValueError('Use reviewed credit-note workflow for this agreement')
    if row.state not in ('active','revoked') or not row.movement_id or row.seats.exists():raise ValueError('Only completely unused advances supported')
    from cwic.models import JournalEntry
    ref=f'sponsorship-unused-return:{row.pk}'
    if returned(row):raise ValueError('Return already recorded')
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    check(actor,line.bank_reference,line.occurred_at,evidence);source_evidence(evidence)
    if evidence in (row.contract_evidence,row.movement.evidence_sha256) or line.occurred_at<row.movement.statement.occurred_at or not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Independent, unmatched return evidence required')
    total=contract_total(row.seat_count,row.unit_kobo)
    lines=unused_refund_lines(total,row.movement.statement.signed_kobo,line.signed_kobo)
    journal=post_journal(reference=ref,occurred_at=line.occurred_at,description='Owner-reviewed return of unused sponsorship advance',lines=lines)
    movement=BankMovement055m.objects.create(statement=line,journal=journal,kind='sponsor_unused_return_m05',evidence_sha256=evidence,reviewed_by=actor)
    row.state='revoked';row.revoked_at=timezone.now();row.save(update_fields=['state','revoked_at'])
    record_event(key=f'sponsor:unused-return:{row.pk}',kind='finance.sponsor_unused_return',payload={'agreement':row.pk,'movement':movement.pk,'actor':str(actor.pk)})
    return movement


@transaction.atomic
def refund_partial_unused(actor,agreement_id,statement_id,evidence):
    require_enabled(actor)
    from .commercial_collection_m15 import lock
    lock()
    from cwic.models import JournalEntry,DomainEvent
    from django.db.models import Sum
    from .sponsorship_rules_m05 import unused_partial_return_lines
    row=Agreement.objects.select_for_update().select_related('movement__statement').get(pk=agreement_id)
    from .opay_sponsor_m51a import block_generic_return
    block_generic_return(row)
    from .sponsor_invoice_r14 import has_installments,RETURN,returned
    from cwic.models import DomainEvent
    if has_installments(row) or DomainEvent.objects.filter(kind=RETURN,payload__agreement=row.pk).exists():raise ValueError('Use reviewed credit-note workflow for this agreement')
    if row.state!='revoked' or not row.movement_id or row.seats.exists():raise ValueError('Only revoked never-allocated advances supported')
    if JournalEntry.objects.filter(reference=f'sponsorship-unused-return:{row.pk}').exists():raise ValueError('Full return already recorded')
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    check(actor,line.bank_reference,line.occurred_at,evidence);source_evidence(evidence)
    if evidence in (row.contract_evidence,row.movement.evidence_sha256) or line.occurred_at<row.movement.statement.occurred_at or not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Independent unmatched debit required')
    if DomainEvent.objects.filter(kind='finance.sponsor_partial_unused_return',payload__evidence=evidence).exists():raise ValueError('Return evidence already used')
    total=contract_total(row.seat_count,row.unit_kobo)
    if row.movement.statement.signed_kobo!=total:raise ValueError('Funding mismatch')
    previous=returned(row)
    lines=unused_partial_return_lines(total,previous,line.signed_kobo)
    journal=post_journal(reference=f'sponsorship-partial-return:{row.pk}:{line.pk}',occurred_at=line.occurred_at,description='Owner-reviewed partial unused advance return',lines=lines)
    movement=BankMovement055m.objects.create(statement=line,journal=journal,kind='sponsor_partial_return',evidence_sha256=evidence,reviewed_by=actor)
    record_event(key=f'sponsor:partial-return:{row.pk}:{line.pk}',kind='finance.sponsor_partial_unused_return',payload={'agreement':row.pk,'movement':movement.pk,'evidence':evidence,'actor':str(actor.pk)})
    return movement


@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def manage(request):
    from .owner_views056 import owner
    if not owner(request):return HttpResponseForbidden()
    notice='';instructions={}
    if request.method=='POST':
        if not request.is_secure() or not settings.CW_OWNER_MFA_REQUIRED or not verified(request,OwnerMFA.objects.filter(user=request.user).first()) or time.time()-request.session['cw_owner_mfa']['at']>300:return HttpResponseForbidden('Fresh owner MFA required.')
        data=request.POST;actor=request.user
        try:
            action=data.get('action')
            if action=='register':register(actor,data['name'],data['reference'])
            elif action=='agreement':create_agreement(actor,int(data['sponsor']),int(data['university']),data['reference'],int(data['seats']),int(data['unit_kobo']),data['evidence'])
            elif action=='renew':renew_draft(actor,int(data['agreement']),data['reference'],int(data['seats']),int(data['unit_kobo']),data['evidence'])
            elif action=='unused_refund':refund_unused(actor,int(data['agreement']),int(data['statement']),data['evidence'])
            elif action=='partial_unused_refund':refund_partial_unused(actor,int(data['agreement']),int(data['statement']),data['evidence'])
            elif action=='fund':fund(actor,int(data['agreement']),int(data['statement']),data['evidence'])
            elif action in ('opay_start','opay_check','opay_fund','opay_final_reversal'):
                from . import opay_sponsor_m51a as opay
                def authorize_commit():
                    if not owner(request) or not verified(request,OwnerMFA.objects.filter(user=request.user).first()) or time.time()-request.session['cw_owner_mfa']['at']>300:raise PermissionError('Fresh owner MFA required')
                ident=int(data['agreement'])
                if action=='opay_start':instructions=opay.start(actor,ident,data['method'],authorize_commit)
                elif action=='opay_check':opay.reconcile(ident,actor=actor,authorize_commit=authorize_commit)
                elif action=='opay_final_reversal':
                    from django.utils.dateparse import parse_datetime
                    from .opay_sponsor_reversal_m51a import post
                    authorize_commit()
                    post(actor,ident,int(data['statement']),data['case_id'],data['kind'],data['allocation'],int(data['amount']),parse_datetime(data['occurred_at']),data['report'],data['evidence'],data['reason'],data.get('attested')=='yes')
                else:
                    from django.utils.dateparse import parse_datetime
                    opay.fund(actor,ident,int(data['statement']),data['order'],int(data['gross']),int(data['fee']),int(data['net']),parse_datetime(data['paid_at']),data['report'],data['evidence'],data.get('attested')=='yes')
            elif action=='allocate':allocate(actor,int(data['agreement']),data['student'])
            elif action=='revoke_seat':revoke_seat(actor,int(data['seat']))
            elif action=='revoke_agreement':revoke_agreement(actor,int(data['agreement']))
            else:raise ValueError('Unknown action')
            notice='Recorded. Review the updated agreement and evidence before continuing.'
        except (ValueError,TypeError,KeyError,PermissionError,ValidationError,IntegrityError,ObjectDoesNotExist):notice='Request rejected. Check activation, identifiers, evidence, scope and balance. No new payment initiated.'
    now=timezone.now()
    rows=Agreement.objects.select_related('sponsor','university').annotate(allocated=Count('seats'),unrevoked=Count('seats',filter=Q(seats__revoked_at__isnull=True,seats__user__isnull=False))).order_by('-pk')[:100]
    summary=[{'row':r,'status':'expired' if r.state=='active' and r.ends_at and r.ends_at<=now else r.state,'total_kobo':contract_total(r.seat_count,r.unit_kobo),'remaining':r.seat_count-r.allocated,'current':r.unrevoked if r.state=='active' and r.ends_at and r.ends_at>now else 0} for r in rows]
    institutions=University.objects.annotate(members=Count('academicunit__academicmembership',filter=Q(academicunit__academicmembership__verified=True,academicunit__academicmembership__user__is_active=True,academicunit__academicmembership__user__email_verified=True),distinct=True),representatives=Count('academicunit__representativegrant',filter=Q(academicunit__representativegrant__active=True,academicunit__representativegrant__expires_at__gt=now),distinct=True)).order_by('name')[:100]
    from .opay_sponsor_m51a import available as opay_available, INTENT
    from cwic.models import DomainEvent
    reservations=list(DomainEvent.objects.filter(kind=INTENT,payload__agreement__in=[r['row'].pk for r in summary])[:101])
    from .models import CommerceReceiptM01
    receipts={r.reference:r for r in CommerceReceiptM01.objects.filter(provider='opay',sandbox=False,payment__isnull=True,reference__in=[e.payload['reference'] for e in reservations])}
    reservations=[(e.payload['agreement'],e.payload['reference'],receipts[e.payload['reference']].state if e.payload['reference'] in receipts else 'review') for e in reservations]
    from .opay_reversal_m51a import FINAL_REVERSAL_CONTRACT_ACCEPTED
    from .opay_contract_m51a import LIVE_CONTRACT_ACCEPTED
    return render(request,'accounts/sponsorship_m05.html',{'notice':notice,'opay_reversal_ready':LIVE_CONTRACT_ACCEPTED is True and FINAL_REVERSAL_CONTRACT_ACCEPTED is True,'opay_available':opay_available(request.user),'opay_instructions':instructions,'opay_reservations':sorted(reservations),'enabled':enabled(),'sponsors':SponsorM05.objects.order_by('name')[:100],'agreements':summary,'seats':Seat.objects.select_related('agreement').order_by('-pk')[:100],'institutions':institutions})
