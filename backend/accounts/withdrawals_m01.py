"""Conservative manual referral payouts; never transmits funds.

Settlement must be independently bank matched. Confirmed partial reversals proportionally reduce the eligible reward. Already paid money remains
recorded and reduces future available funds. Existing partner rules untouched.
"""
import uuid
from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from .models import StudentUser,StudentCommissionM01,StudentWithdrawalM01,SubscriptionPayment,ReferralAttribution,GoogleSettlementAllocationM01,GoogleOrderM01,StudentRecoveryReceiptM01,RewardLedgerEntryM14,RewardReviewCaseM14,RewardRecoveryM14
from .withdrawal_rules_m01 import balances,require_amount
from .withdrawal_policy_m14 import active_minimum,reservation_minimum
from .models import CampusBusinessSettings
from .settlement_evidence_m01 import google_bank_matches,paystack_bank_matches
from .personal_policy_m13 import expected_amount
from .payout_recovery_rules_m01 import verify_binding
from .payout_destination_m01 import destination,matches as destination_matches,remaining_commission
from cwic.models import DomainEvent,FinanceAttachment,BankStatementLine,BankMovement055m,BankSettlementPayment,PaymentReversal055k
from cwic.accounting055m import unmatched
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from cwic.services import post_journal,record_event


def enabled():
    return getattr(settings,'CW_STUDENT_WITHDRAWALS_ENABLED',False) and getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled') in ('all','plus') and len(getattr(settings,'CW_PAYOUT_DESTINATION_KEY','').encode())>=32 and not settings.DEBUG and settings.CW_OWNER_MFA_REQUIRED and settings.CW_TRUST_REQUIRED and settings.CWIC_CANDIDATE_ENABLED


def valid_student(user):
    return user.is_active and user.email_verified and not user.is_staff and not user.is_superuser


def require_owner(actor):
    from .business_m09 import owner
    owner(actor,lock=True)


def wallet(user):
    qualified=pending=0
    qualified_commission_ids=set()
    qualified_commission_bank_at={}
    qualified_commission_amounts={}
    rows=StudentCommissionM01.objects.filter(referrer=user).select_related('receipt__payment','policy_binding__personal_activation__policy','policy_binding__attribution','policy_binding__appointment')
    payment_ids=[r.receipt.payment_id for r in rows if r.receipt.payment_id and not r.receipt.sandbox]
    reversals={r['payment_id']:r['total'] for r in PaymentReversal055k.objects.filter(payment_id__in=payment_ids).values('payment_id').annotate(total=Sum('amount_kobo'))}
    matches={r.payment_id:r.settlement for r in BankSettlementPayment.objects.filter(payment_id__in=payment_ids).select_related('settlement')}
    from .mixed_paystack_r72 import bank_evidence
    from django.core.exceptions import ObjectDoesNotExist
    # Do not route OPay bank credit through Paystack batch inspection.
    paystack_ids={r.receipt.payment_id for r in rows if r.receipt.provider=='paystack' and not r.receipt.sandbox}
    settlement_rows={s.pk:s for payment_id,s in matches.items() if payment_id in paystack_ids}
    bank={}
    for s in settlement_rows.values():
        try:bank[s.pk]=bank_evidence(s)
        except (ValueError,KeyError,TypeError,ObjectDoesNotExist):pass
    # Revalidate the full settlement, not merely a single member payment and a matching credit.
    from cwic.models import SettlementReversal055m
    allocation_totals={}
    for s_id,settlement in settlement_rows.items():
        members=BankSettlementPayment.objects.filter(settlement_id=s_id)
        valid=members.filter(payment__verified=True,payment__verified_at__isnull=False,payment__verified_at__lte=settlement.settled_at)
        total=valid.aggregate(n=Sum('payment__amount_ngn'))['n']
        deductions=SettlementReversal055m.objects.filter(settlement_id=s_id).aggregate(n=Sum('reversal__amount_kobo'))['n'] or 0
        if valid.count()==members.count() and total is not None:allocation_totals[s_id]=(int(total*100),deductions)
    partner_users=set(ReferralAttribution.objects.filter(user_id__in=[r.receipt.user_id for r in rows]).values_list('user_id',flat=True))
    for r in rows:
        receipt=r.receipt;p=receipt.payment
        if receipt.provider=='google_order' and not receipt.sandbox:
            order=GoogleOrderM01.objects.filter(order_id=receipt.reference,purchase__receipt__user_id=receipt.user_id,purchase__receipt__sandbox=False).first()
            if not order or receipt.user_id==r.referrer_id or receipt.amount_kobo!=order.amount_kobo or r.amount_kobo!=expected_amount(r,partner=receipt.user_id in partner_users):continue
            amount=remaining_commission(r.amount_kobo,order.amount_kobo,order.refund_kobo)
            allocation=GoogleSettlementAllocationM01.objects.select_related('movement__statement').filter(order=order).first()
            original_match=False
            if allocation and allocation.gross_kobo==order.amount_kobo and allocation.movement.kind=='google_settlement_m01':
                if order.state in ('PARTIALLY_REFUNDED','REFUNDED') and order.refund_kobo:
                    from .google_refund_evidence_r36 import verified_refund_allocation
                    original_match=verified_refund_allocation(order,allocation)
                elif order.state=='PROCESSED' and not order.refund_kobo:
                    from .google_netted_settlement_r45 import validated_deduction
                    from django.core.exceptions import ObjectDoesNotExist
                    batch=list(GoogleSettlementAllocationM01.objects.filter(movement_id=allocation.movement_id).order_by('order_id')[:501])
                    try:
                        deduction=validated_deduction(allocation.movement,batch)
                        original_match=google_bank_matches(bank_credit=allocation.movement.statement.signed_kobo+deduction,allocated_net=sum(a.net_kobo for a in batch),allocation_net=allocation.net_kobo,gross=allocation.gross_kobo,event_at=order.event_at,bank_at=allocation.movement.statement.occurred_at,now=timezone.now())
                    except (ValueError,TypeError,KeyError,ObjectDoesNotExist):original_match=False
            if original_match:
                qualified+=amount;qualified_commission_ids.add(r.pk);qualified_commission_bank_at[r.pk]=allocation.movement.statement.occurred_at;qualified_commission_amounts[r.pk]=amount
            else:
                # Unverified provider refund observations must not erase a booked
                # liability. A verified full reversal legitimately leaves zero.
                pending+=r.amount_kobo if order.refund_kobo else amount
            continue
        if receipt.provider=='opay':
            # Preserve the recorded liability even while merchant or evidence
            # gates prevent bank qualification. Never use the Paystack verifier.
            if (receipt.sandbox or not p or not p.verified or not p.verified_at or p.plan!='monthly'
                    or p.user_id!=receipt.user_id or r.referrer_id==receipt.user_id
                    or receipt.amount_kobo!=p.amount_ngn*100 or receipt.reference!=p.external_reference
                    or r.amount_kobo<=0):continue
            from .payment_guard034 import OPAY_REFERENCE
            if not isinstance(receipt.reference,str) or not OPAY_REFERENCE.fullmatch(receipt.reference):continue
            remaining=remaining_commission(r.amount_kobo,receipt.amount_kobo,reversals.get(p.pk,0))
            s=matches.get(p.pk)
            try:
                if not s or r.amount_kobo!=expected_amount(r,partner=receipt.user_id in partner_users):raise ValueError('OPay reward evidence not ready')
                from .opay_reward_wallet_m51a import inspect_wallet_part
                amount,bank_at=inspect_wallet_part(r,s,timezone.now())
                if amount!=remaining:raise ValueError('OPay reversal evidence changed')
            except (ValueError,KeyError,TypeError,ObjectDoesNotExist):
                # An unverified reversal must not erase the booked liability.
                # Held amount is not withdrawable and does not post a journal.
                pending+=r.amount_kobo
            else:
                if amount:
                    qualified+=amount;qualified_commission_ids.add(r.pk);qualified_commission_bank_at[r.pk]=bank_at;qualified_commission_amounts[r.pk]=amount
            continue
        if receipt.sandbox or receipt.provider!='paystack' or not p or not p.verified or not p.verified_at or p.plan!='monthly' or p.user_id!=receipt.user_id or r.referrer_id==receipt.user_id or receipt.amount_kobo!=p.amount_ngn*100 or r.amount_kobo!=expected_amount(r,partner=receipt.user_id in partner_users) or r.amount_kobo<=0:
            continue
        from .payment_guard034 import is_opay_reference
        from .paystack_refund_evidence_r37 import verified_total
        try:
            if receipt.state!='verified' or receipt.reference!=p.external_reference or is_opay_reference(p.external_reference):
                raise ValueError('Paystack receipt identity conflict')
            refund=verified_total(p)
            if refund!=reversals.get(p.pk,0):
                raise ValueError('Paystack reversal aggregate conflict')
        except (ValueError,KeyError,TypeError,ObjectDoesNotExist):
            pending+=r.amount_kobo
            continue
        remaining=remaining_commission(r.amount_kobo,receipt.amount_kobo,refund)
        if not remaining:continue
        s=matches.get(p.pk);line,bank_credit=bank.get(s.pk,(None,None)) if s else (None,None)
        if s and line and s.pk in allocation_totals and line.occurred_at>=r.created_at and paystack_bank_matches(gross=s.gross_kobo,fee=s.fee_kobo,net=s.net_kobo,deduction=s.deduction_kobo,allocated_gross=allocation_totals[s.pk][0],allocated_deduction=allocation_totals[s.pk][1],bank_credit=bank_credit,payment_gross=receipt.amount_kobo,payment_verified_at=p.verified_at,settled_at=s.settled_at,bank_at=line.occurred_at,now=timezone.now(),reference_matches=line.bank_reference==s.bank_reference):
            qualified+=remaining;qualified_commission_ids.add(r.pk);qualified_commission_bank_at[r.pk]=line.occurred_at;qualified_commission_amounts[r.pk]=remaining
        else:pending+=remaining
    # Prospective personal-policy commissions are held until their exact settlement
    # evidence has been journaled into the liability ledger. Legacy rows keep the
    # original wallet path.
    from .financial_core_m14 import activation_for,wallet_reward_totals
    from .financial_core_rules_m14 import personal_commission_hold_required
    for r in rows:
        if r.pk not in qualified_commission_ids or not r.policy_binding_id:
            continue
        settlement_at=qualified_commission_bank_at.get(r.pk)
        personal_ledger_activation=activation_for('personal_ledger',settlement_at) if settlement_at else None
        if personal_ledger_activation:
            entries=RewardLedgerEntryM14.objects.filter(source_key=f'personal-commission:{r.pk}')
            ledger_entry=entries.first() if r.receipt.provider=='opay' else entries.only('cash_eligible').first()
            eligible=bool(ledger_entry and ledger_entry.cash_eligible)
            if eligible and r.receipt.provider=='opay':
                from .financial_core_m14 import _entry_net
                eligible=(ledger_entry.category=='personal_commission' and ledger_entry.source_type=='student_commission'
                    and ledger_entry.source_id==r.pk and ledger_entry.beneficiary_id==r.referrer_id
                    and ledger_entry.amount_kobo==r.amount_kobo and _entry_net(ledger_entry)==qualified_commission_amounts[r.pk])
            if personal_commission_hold_required(ledger_active=True,entry_exists=bool(ledger_entry),cash_eligible=eligible):
                amount=qualified_commission_amounts.get(r.pk,0)
                if amount>0:
                    qualified=max(0,qualified-amount);pending+=amount
    reward_totals=wallet_reward_totals(user)
    qualified+=reward_totals['additional_qualified_kobo']
    requests=StudentWithdrawalM01.objects.filter(referrer=user)
    reserved=requests.filter(state__in=['requested','approved']).aggregate(n=Sum('amount_kobo'))['n'] or 0
    paid=requests.filter(state='paid').aggregate(n=Sum('amount_kobo'))['n'] or 0
    recovered=(StudentRecoveryReceiptM01.objects.filter(referrer=user).aggregate(n=Sum('amount_kobo'))['n'] or 0) + (RewardRecoveryM14.objects.filter(withdrawal__referrer=user).aggregate(n=Sum('amount_kobo'))['n'] or 0)
    activation,minimum=active_minimum()
    result=balances(qualified,pending,reserved,max(0,paid-recovered),minimum)
    result['minimum_activation_id']=activation.pk if activation else None
    result['gross_withdrawn_kobo']=paid;result['recovered_kobo']=recovered
    result['reward_ledger_qualified_kobo']=reward_totals['additional_qualified_kobo']
    result['reward_ledger_held_kobo']=reward_totals['held_reward_kobo']
    result['personal_ledger_kobo']=reward_totals['personal_ledger_kobo']
    result['withdrawal_hold']=reward_totals['withdrawal_hold']
    from .policy_invalidation_m09_r33 import assert_minimum_current
    result['new_policy_hold']=reward_totals.get('new_policy_hold',False)
    try:assert_minimum_current(minimum)
    except ValueError:result['new_policy_hold']=True
    if result['new_policy_hold']:result['available_kobo']=0
    result['open_reward_review_cases']=reward_totals['open_review_cases']
    if result['withdrawal_hold']:
        result['available_kobo']=0;result['transfer_ready_kobo']=0
    return result


def lock_wallet(user_id):
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    # Lock source payments before owner/referrer, matching reversal lock order.
    ids=StudentCommissionM01.objects.filter(referrer_id=user_id,receipt__payment__isnull=False).values_list('receipt__payment_id',flat=True)
    list(SubscriptionPayment.objects.select_for_update().filter(pk__in=ids).order_by('pk'))
    store_refs=StudentCommissionM01.objects.filter(referrer_id=user_id,receipt__provider='google_order',receipt__sandbox=False).values_list('receipt__reference',flat=True)
    list(GoogleOrderM01.objects.select_for_update().filter(order_id__in=store_refs).order_by('pk'))
    list(RewardLedgerEntryM14.objects.select_for_update().filter(beneficiary_id=user_id).order_by('pk'))
    return StudentUser.objects.select_for_update().get(pk=user_id)


def event(row,action,actor):
    record_event(key=f'student-withdrawal:{row.pk}:{action}',kind=f'finance.student_withdrawal_{action}',payload={'id':row.pk,'actor':str(actor.pk),'referrer':str(row.referrer_id),'amount_kobo':row.amount_kobo})


@transaction.atomic
def request_withdrawal(user,amount,key,bank_code=None,account_number=None,*,policy_revision=None):
    if not enabled():raise ValueError('Withdrawals are not activated.')
    if not isinstance(key,str):raise ValueError('Request ID required.')
    try:key=uuid.UUID(key)
    except (ValueError,TypeError,AttributeError):raise ValueError('Invalid request ID.') from None
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    user=lock_wallet(user.pk)
    if not valid_student(user):raise PermissionError('Verified student required')
    digest,last4=destination(settings.CW_PAYOUT_DESTINATION_KEY,user.pk,bank_code,account_number)
    old=StudentWithdrawalM01.objects.filter(referrer=user,request_key=key).first()
    if old:
        if type(amount) is not int or amount!=old.amount_kobo or old.destination_digest!=digest:raise ValueError('Request ID already used for another amount.')
        return old
    if StudentWithdrawalM01.objects.filter(referrer=user,state__in=['requested','approved']).exists():raise ValueError('An existing withdrawal is awaiting review.')
    activation,minimum=active_minimum()
    from .policy_invalidation_m09_r33 import assert_minimum_current,revision
    assert_minimum_current(minimum)
    if policy_revision is not None and policy_revision!=revision():raise ValueError('Financial policy changed; review current withdrawal terms')
    from .financial_core_m14 import reconcile_refunded_entries
    reconcile_refunded_entries(limit=500,beneficiary_id=user.pk,force=True)
    current_wallet=wallet(user)
    if current_wallet.get('withdrawal_hold'):
        raise ValueError('Financial reward review is open; withdrawal is held.')
    require_amount(amount,current_wallet['available_kobo'],minimum)
    row=StudentWithdrawalM01.objects.create(referrer=user,amount_kobo=amount,request_key=key,destination_digest=digest,destination_bank=bank_code,destination_last4=last4,minimum_activation=activation,minimum_kobo_at_request=minimum)
    from .financial_core_m14 import allocate_withdrawal_sources
    allocation=allocate_withdrawal_sources(row)
    event(row,'requested',user);return row


@transaction.atomic
def verify_beneficiary(actor,pk,*,bank_code,account_number,evidence,method,attested=False,expected_name=None):
    """Separate owner review of independently sourced bank evidence, not automatic bank resolution."""
    require_owner(actor)
    if not enabled() or attested is not True or method not in ('bank_name_enquiry','bank_verified_document','paystack_account_resolve'):
        raise ValueError('Independent bank verification required')
    user=lock_wallet(StudentWithdrawalM01.objects.get(pk=pk).referrer_id)
    row=StudentWithdrawalM01.objects.select_for_update().get(pk=pk)
    if row.state!='requested' or not valid_student(user):raise ValueError('Request not eligible for verification')
    if not destination_matches(row.destination_digest,settings.CW_PAYOUT_DESTINATION_KEY,user.pk,bank_code,account_number):raise ValueError('Destination mismatch')
    source_evidence(evidence)
    attachment=FinanceAttachment.objects.get(sha256=evidence)
    if attachment.uploaded_by_id!=actor.pk or attachment.created_at<row.created_at:raise ValueError('Fresh independently obtained bank evidence required')
    if DomainEvent.objects.filter(kind='finance.student_beneficiary_verified',payload__evidence=evidence).exclude(key=f'student-beneficiary:{row.pk}').exists():raise ValueError('Bank evidence already bound to another withdrawal')
    if method=='paystack_account_resolve':
        from .paystack_service import resolve_bank_account
        from .commerce_closure_rules_m01 import verify_bank_result
        verify_bank_result(resolve_bank_account(bank_code,account_number),account_number,expected_name)
        require_owner(actor)
    record_event(key=f'student-beneficiary:{row.pk}',kind='finance.student_beneficiary_verified',payload={'withdrawal':row.pk,'destination_digest':row.destination_digest,'bank':row.destination_bank,'evidence':evidence,'method':method,'actor':str(actor.pk)})
    return row


def verified_destination(row,evidence):
    from datetime import timedelta
    record=DomainEvent.objects.filter(key=f'student-beneficiary:{row.pk}',kind='finance.student_beneficiary_verified').first()
    if not record or record.created_at<timezone.now()-timedelta(days=7) or not verify_binding(record.payload,withdrawal_id=row.pk,digest=row.destination_digest,bank=row.destination_bank,evidence=evidence):
        raise ValueError('Fresh separate beneficiary verification required')
    source_evidence(evidence)


@transaction.atomic
def pretransfer(actor,pk):
    """Fresh balance and destination check before owner sends a manual payment."""
    require_owner(actor)
    user=lock_wallet(StudentWithdrawalM01.objects.get(pk=pk).referrer_id)
    row=StudentWithdrawalM01.objects.select_for_update().get(pk=pk)
    if not enabled() or row.state!='approved' or not valid_student(user):raise ValueError('No transfer authorized')
    verified_destination(row,row.destination_evidence)
    from .financial_core_m14 import reconcile_refunded_entries
    reconcile_refunded_entries(limit=500,beneficiary_id=user.pk,force=True)
    current_wallet=wallet(user)
    if current_wallet.get('withdrawal_hold'):raise ValueError('Financial reward review blocks transfer readiness')
    require_amount(row.amount_kobo,current_wallet['transfer_ready_kobo'],reservation_minimum(row))
    from .financial_core_m14 import verify_withdrawal_allocations
    verify_withdrawal_allocations(row)
    return row


@transaction.atomic
def record_recovery_for_reversal(reversal):
    """Immutable wallet exposure snapshot, not a fabricated bank recovery or general-ledger entry."""
    commission=StudentCommissionM01.objects.filter(receipt__payment_id=reversal.payment_id).first()
    if not commission:return
    ref=lock_wallet(commission.referrer_id)
    if DomainEvent.objects.filter(key=f'student-recovery:reversal:{reversal.pk}').exists():return
    totals=wallet(ref)
    record_event(key=f'student-recovery:reversal:{reversal.pk}',kind='finance.student_referral_recovery',payload={'referrer':str(ref.pk),'reversal':reversal.pk,'qualified_kobo':totals['qualified_kobo'],'paid_kobo':totals['paid_kobo'],'reserved_kobo':totals['reserved_kobo'],'paid_recovery_kobo':totals['paid_recovery_kobo'],'reservation_shortfall_kobo':totals['reservation_shortfall_kobo']})


@transaction.atomic
def review(actor,pk,action,attested=False,*,bank_code=None,account_number=None,destination_evidence=None):
    require_owner(actor)
    if action not in ('approve','cancel') or attested is not True:raise ValueError('Explicit owner attestation required')
    user=lock_wallet(StudentWithdrawalM01.objects.get(pk=pk).referrer_id)
    row=StudentWithdrawalM01.objects.select_for_update().get(pk=pk)
    if action=='approve':
        if not enabled() or row.state!='requested' or not valid_student(user):raise ValueError('Withdrawal cannot be approved')
        from .financial_core_m14 import reconcile_refunded_entries
        reconcile_refunded_entries(limit=500,beneficiary_id=user.pk,force=True)
        w=wallet(user)
        if w.get('withdrawal_hold'):raise ValueError('Financial reward review blocks approval')
        require_amount(row.amount_kobo,max(0,w['qualified_kobo']-w['paid_kobo']),reservation_minimum(row))
        if not destination_matches(row.destination_digest,settings.CW_PAYOUT_DESTINATION_KEY,user.pk,bank_code,account_number):raise ValueError('Bank destination does not match student request')
        verified_destination(row,destination_evidence)
        # Validate the reserved sources before approving, not only at manual transfer.
        from .financial_core_m14 import verify_withdrawal_allocations
        verify_withdrawal_allocations(row)
        row.state='approved';row.approved_at=timezone.now();row.approved_by=actor;row.destination_evidence=destination_evidence
        row.save(update_fields=['state','approved_at','approved_by','destination_evidence','updated_at'])
    else:
        if row.state not in ('requested','approved'):raise ValueError('Withdrawal is not open')
        row.state='cancelled';row.save(update_fields=['state','updated_at'])
    event(row,action,actor);return row


@transaction.atomic
def confirm(actor,pk,statement_id,evidence,*,bank_code=None,account_number=None):
    """Record an already-sent transfer, not authorization to send money."""
    require_owner(actor)
    user=lock_wallet(StudentWithdrawalM01.objects.get(pk=pk).referrer_id)
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    row=StudentWithdrawalM01.objects.select_for_update().get(pk=pk)
    if row.state=='paid':
        if row.bank_movement.statement_id!=line.pk or row.bank_movement.evidence_sha256!=evidence:raise ValueError('Different payout already confirmed')
        return row
    if row.state!='approved' or not row.approved_at or not row.destination_evidence:raise ValueError('Approved destination and withdrawal required')
    if not destination_matches(row.destination_digest,settings.CW_PAYOUT_DESTINATION_KEY,user.pk,bank_code,account_number):raise ValueError('Transfer destination does not match approved request')
    if evidence==row.destination_evidence:raise ValueError('Separate transfer evidence required')
    source_evidence(row.destination_evidence)
    from .financial_core_m14 import reconcile_refunded_entries
    reconcile_refunded_entries(limit=500,beneficiary_id=user.pk,force=True)
    current_wallet=wallet(user)
    if current_wallet.get('withdrawal_hold'):raise ValueError('Financial reward review blocks payout confirmation')
    require_amount(row.amount_kobo,row.amount_kobo,reservation_minimum(row))
    from .financial_core_m14 import verify_withdrawal_allocations
    payout_lines=verify_withdrawal_allocations(row)
    if line.signed_kobo!=-row.amount_kobo or line.occurred_at<row.approved_at or not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Exact unmatched bank debit after approval required')
    check(actor,line.bank_reference,line.occurred_at,evidence);source_evidence(evidence)
    # Allocated M14 liabilities are settled against payable accounts; only legacy
    # unallocated referral earnings retain the historical cash-basis expense path.
    journal=post_journal(reference=f'student-payout:{row.pk}',occurred_at=line.occurred_at,description='Owner-reviewed student and ambassador reward cash payout',lines=payout_lines)
    row.bank_movement=BankMovement055m.objects.create(statement=line,journal=journal,kind='student_referral_payout',evidence_sha256=evidence,reviewed_by=actor)
    row.state='paid';row.save(update_fields=['bank_movement','state','updated_at']);event(row,'paid',actor)
    totals=wallet(user)
    record_event(key=f'student-recovery:payout:{row.pk}',kind='finance.student_referral_recovery',payload={'referrer':str(user.pk),'withdrawal':row.pk,'paid_recovery_kobo':totals['paid_recovery_kobo'],'reservation_shortfall_kobo':totals['reservation_shortfall_kobo']})
    return row


def reconcile_recovery(limit=50):
    """Record bounded recovery observations after confirmed reversals; no money movement."""
    from django.db.models import Exists,OuterRef,Value,CharField
    from django.db.models.functions import Concat,Cast
    if type(limit) is not int or not 1<=limit<=100:raise ValueError('Invalid batch size')
    eligible=StudentCommissionM01.objects.filter(receipt__payment_id=OuterRef('payment_id'),receipt__sandbox=False)
    done=DomainEvent.objects.filter(key=Concat(Value('student-recovery:reversal:'),Cast(OuterRef('pk'),output_field=CharField())))
    rows=list(PaymentReversal055k.objects.annotate(has_commission=Exists(eligible),observed=Exists(done)).filter(has_commission=True,observed=False).order_by('pk')[:limit])
    for row in rows:record_recovery_for_reversal(row)
    return {'processed':len(rows),'money_moved':False}


@transaction.atomic
def record_returned_cash(actor,user_id,statement_id,evidence,withdrawal_id=None):
    """Post actually returned cash; never fabricate a recovery or initiate a debit."""
    require_owner(actor)
    if withdrawal_id is not None:
        from .financial_core_m14 import record_reward_cash_return
        row=StudentWithdrawalM01.objects.get(pk=withdrawal_id,referrer_id=user_id)
        return record_reward_cash_return(actor,row.pk,statement_id,evidence)
    if StudentWithdrawalM01.objects.filter(referrer_id=user_id,state='paid',reward_allocations_m14__isnull=False).exists():
        raise ValueError('A reward-allocated payout requires its exact withdrawal ID for cash recovery.')
    if not enabled():raise ValueError('Withdrawals not enabled')
    user=lock_wallet(user_id)
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    check(actor,line.bank_reference,line.occurred_at,evidence);source_evidence(evidence)
    if line.signed_kobo<=0 or not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Unmatched bank credit required')
    if line.signed_kobo>wallet(user)['paid_recovery_kobo']:raise ValueError('Returned cash exceeds current recovery exposure')
    j=post_journal(reference=f'student-return:{line.pk}',occurred_at=line.occurred_at,description='Evidence-reviewed return of referral cash',lines=[('bank',line.signed_kobo,0),('commission_expense',0,line.signed_kobo)])
    m=BankMovement055m.objects.create(statement=line,journal=j,kind='student_referral_return',evidence_sha256=evidence,reviewed_by=actor)
    row=StudentRecoveryReceiptM01.objects.create(referrer=user,movement=m,amount_kobo=line.signed_kobo)
    record_event(key=f'student-return:{row.pk}',kind='finance.student_referral_cash_return',payload={'referrer':str(user.pk),'amount_kobo':line.signed_kobo,'movement':m.pk})
    return row
