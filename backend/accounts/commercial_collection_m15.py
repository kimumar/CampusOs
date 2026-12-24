"""Owner-reviewed partial commercial collections with exact tax/cost evidence.

Each tranche has its own bank credit, delivery evidence, assessed-tax payment and
actual direct-cost movement. Commission is frozen against eligible net proceeds.
No automatic bank transfer is initiated.
"""
from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from cwic.models import BankStatementLine,BankMovement055m,JournalLine
from cwic.accounting055m import unmatched,ledger_balance
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from cwic.services import post_journal
from .models import (CommercialLeadM15,CommercialAgreementM15,CommercialSettlementM15,CommercialRefundM15,
                     CampusBusinessSettings,RewardLedgerEntryM14,RewardWithdrawalAllocationM14,RewardReviewCaseM14)
from .business_m09 import owner,audit,institution_eligible
from .business_rules_m09 import integer,validate
from .commercial_collection_rules_m15 import SUPPORTED,collection_lines,refund_lines


def gate(actor):
    owner(actor,lock=transaction.get_connection().in_atomic_block)
    if settings.DEBUG or not all(getattr(settings,n,False) for n in ('CW_M15_COMMERCIAL_POSTING_ENABLED','CW_OWNER_MFA_REQUIRED','CW_TRUST_REQUIRED','CWIC_CANDIDATE_ENABLED')):raise ValueError('Commercial financial posting is not enabled')


def lock():
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)


def documents(*digests):
    if len(digests)!=len(set(digests)):raise ValueError('Independent evidence documents required')
    for d in digests:source_evidence(d)


@transaction.atomic
def sign(actor,lead_id,amount,signed_at,evidence,attested):
    gate(actor);lock();integer(amount,1)
    lead=CommercialLeadM15.objects.select_for_update().select_related('appointment__user','policy').get(pk=lead_id,state='reviewed')
    a=lead.appointment
    if attested is not True or lead.category not in SUPPORTED or not lead.policy_id or lead.rate_bps!=validate(lead.policy.configuration)['commercial_bps'][lead.category]:raise ValueError('Supported signed agreement and policy required')
    if a.state!='active' or not a.service_until or a.service_until<=timezone.now() or not institution_eligible(a):raise ValueError('Active eligible ambassador required at signing')
    check(actor,'signed commercial agreement',signed_at,evidence);documents(evidence)
    from .campaign_finance_r65 import evidence as unique_evidence
    unique_evidence(evidence)
    from .policy_runtime_m09 import resolve
    _,signed_policy=resolve(signed_at)
    if lead.rate_bps!=signed_policy['commercial_bps'][lead.category]:
        raise ValueError('Unsigned lead terms changed before signing; review a current lead')
    if signed_at<lead.reviewed_at or not a.activated_at or signed_at<a.activated_at or signed_at>=a.service_until or not a.service_periods.filter(starts_at__lte=signed_at,expires_at__gt=signed_at,closed_at__isnull=True).exists():raise ValueError('Contract date outside reviewed service')
    row=CommercialAgreementM15.objects.create(lead=lead,policy=lead.policy,amount_kobo=amount,rate_bps=lead.rate_bps,contract_sha256=evidence,signed_at=signed_at,approved_by=actor)
    audit('commercial_contract_signed',{'contract':row.pk,'lead':lead.pk,'actor':str(actor.pk),'amount_kobo':amount,'rate_bps':row.rate_bps});return row


@transaction.atomic
def collect(actor,agreement_id,statement_id,delivery,evidence,attested,amount_kobo=None,
           tax_statement_id=None,tax_kobo=0,tax_evidence='',direct_cost_statement_id=None,
           direct_cost_kobo=0,direct_cost_evidence='',*,zero_advance_id=None):
    gate(actor);lock()
    row=CommercialAgreementM15.objects.select_for_update().get(pk=agreement_id)
    amount=integer(amount_kobo if amount_kobo is not None else row.amount_kobo,1)
    tax=integer(tax_kobo,0);cost=integer(direct_cost_kobo,0)
    if attested is not True:raise ValueError('Independent delivery, gross collection, tax and direct-cost review required')
    if tax+cost>=amount:raise ValueError('Tax and direct costs must leave positive eligible net proceeds')
    from .commercial_advance_r66 import advance_rows
    from .m15_receipt_r87 import receipt_context,settlement_context
    if (statement_id is None)==(zero_advance_id is None):raise ValueError('Choose exactly one collection source')
    zero_advance=advance_rows(row).get(pk=zero_advance_id,payload__zero_batch__isnull=False) if zero_advance_id is not None else None
    line=receipt_context(zero_advance) if zero_advance else BankStatementLine.objects.select_for_update().get(pk=statement_id)
    provider_advance=zero_advance or advance_rows(row).filter(payload__statement=line.pk).first()
    processing_fee=provider_advance.payload.get('provider_fee',0) if provider_advance else 0
    if tax+cost+processing_fee>=amount:raise ValueError('Total costs must leave positive eligible net proceeds')
    existing=CommercialSettlementM15.objects.filter(delivery_sha256=delivery).select_related('movement','tax_movement','direct_cost_movement').first()
    if existing:
        old_context,old_evidence=settlement_context(existing)
        identity=(existing.agreement_id,old_context.pk,existing.zero_advance_id,existing.amount_kobo,existing.tax_kobo,existing.direct_cost_kobo,old_evidence,existing.tax_movement.statement_id if existing.tax_movement else None,existing.tax_movement.evidence_sha256 if existing.tax_movement else '',existing.direct_cost_movement.statement_id if existing.direct_cost_movement else None,existing.direct_cost_movement.evidence_sha256 if existing.direct_cost_movement else '')
        expected=(row.pk,line.pk,zero_advance_id,amount,tax,cost+processing_fee,evidence,tax_statement_id,tax_evidence,direct_cost_statement_id,direct_cost_evidence)
        if identity!=expected:raise ValueError('Collection evidence already recorded differently')
        from .commercial_advance_r66 import advance_rows,state
        if advance_rows(row).exists():state(row)
        return existing
    from .commercial_advance_r66 import recognition,bound, EARN, state
    advance=recognition(row,line,amount,evidence,zero_advance=zero_advance)
    campaign=bound(row.pk)
    if campaign and not advance:
        from .campaign_checkout_r66 import intent,provider_hold
        if intent(campaign.payload['identity']) or provider_hold(campaign.payload['identity']):raise ValueError('Provider campaign requires reconciled advance')
        # Never book a new delivered-collection tranche before actual delivery.
        from django.utils.dateparse import parse_datetime
        if campaign.payload['state']!='closed' or parse_datetime(campaign.payload['ends_at'])>timezone.now() or line.occurred_at<parse_datetime(campaign.payload['ends_at']):raise ValueError('Use advance receipt until campaign delivery is complete')
    prior=row.settlements.aggregate(n=Sum('amount_kobo'))['n'] or 0
    if prior+amount>row.amount_kobo:raise ValueError('Partial collections exceed signed contract cap')
    check(actor,line.bank_reference,line.occurred_at,evidence);documents(row.contract_sha256,delivery,evidence)
    if (not advance and line.signed_kobo!=amount-processing_fee) or line.occurred_at<row.signed_at or (not advance and not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists()):raise ValueError('Exact bank credit after signing required')
    from .campaign_finance_r65 import evidence as unique_evidence
    unique_evidence(delivery)
    if not advance:unique_evidence(evidence)
    tax_line=tax_movement=cost_line=cost_movement=None
    if tax:
        if not tax_statement_id or not tax_evidence:raise ValueError('Assessed tax payment statement and evidence required')
        tax_line=BankStatementLine.objects.select_for_update().get(pk=tax_statement_id)
        check(actor,tax_line.bank_reference,tax_line.occurred_at,tax_evidence);documents(tax_evidence)
        if tax_line.signed_kobo!=-tax or tax_line.occurred_at<line.occurred_at or not unmatched(BankStatementLine.objects.filter(pk=tax_line.pk)).exists():raise ValueError('Exact unmatched tax debit after collection required')
        # The tax must have been assessed and booked before the bank payment.
        if tax>max(0,-ledger_balance(tax_line.occurred_at,'tax_payable')):raise ValueError('Tax payment exceeds an assessed tax liability')
    elif tax_statement_id or tax_evidence:raise ValueError('Do not supply tax evidence without a tax amount')
    if cost:
        if not direct_cost_statement_id or not direct_cost_evidence:raise ValueError('Direct-cost bank statement and evidence required')
        cost_line=BankStatementLine.objects.select_for_update().get(pk=direct_cost_statement_id)
        check(actor,cost_line.bank_reference,cost_line.occurred_at,direct_cost_evidence);documents(direct_cost_evidence)
        if cost_line.signed_kobo!=-cost or cost_line.occurred_at<line.occurred_at or not unmatched(BankStatementLine.objects.filter(pk=cost_line.pk)).exists():raise ValueError('Exact unmatched direct-cost debit after collection required')
    elif direct_cost_statement_id or direct_cost_evidence:raise ValueError('Do not supply direct-cost evidence without a cost amount')
    if tax_line and cost_line and tax_line.pk==cost_line.pk:raise ValueError('Tax and direct cost require separate bank movements')
    if tax:unique_evidence(tax_evidence)
    if cost:unique_evidence(direct_cost_evidence)
    documents(*([row.contract_sha256,delivery,evidence]+([tax_evidence] if tax else [])+([direct_cost_evidence] if cost else [])))
    eligible=amount-tax-cost-processing_fee
    reward,lines=collection_lines(amount,row.rate_bps,eligible)
    posted_at=timezone.now() if advance else line.occurred_at
    if advance:
        lines=[('deferred_revenue',d,c) if a=='bank' else (a,d,c) for a,d,c in lines]
        journal=post_journal(reference=f'r66-advance-earn:{advance.pk}',occurred_at=posted_at,description='Reviewed earned M15 advance and commission',lines=lines)
        movement=None if zero_advance else BankMovement055m.objects.get(pk=advance.payload['movement'])
    else:
        journal=post_journal(reference=f'm15-commercial:{row.pk}:{line.pk}',occurred_at=posted_at,description='Reviewed partial commercial delivery and commission liability',lines=lines)
        movement=BankMovement055m.objects.create(statement=line,journal=journal,kind='commercial_collection_m15',evidence_sha256=evidence,reviewed_by=actor)
    if tax_line:
        tax_journal=post_journal(reference=f'm15-commercial-tax:{row.pk}:{tax_line.pk}',occurred_at=tax_line.occurred_at,description='Evidence-reviewed assessed commercial tax payment',lines=[('tax_payable',tax,0),('bank',0,tax)])
        tax_movement=BankMovement055m.objects.create(statement=tax_line,journal=tax_journal,kind='commercial_tax_payment_m15',evidence_sha256=tax_evidence,reviewed_by=actor)
    if cost_line:
        cost_journal=post_journal(reference=f'm15-commercial-cost:{row.pk}:{cost_line.pk}',occurred_at=cost_line.occurred_at,description='Evidence-reviewed direct commercial delivery cost',lines=[('commercial_direct_cost_expense',cost,0),('bank',0,cost)])
        cost_movement=BankMovement055m.objects.create(statement=cost_line,journal=cost_journal,kind='commercial_direct_cost_m15',evidence_sha256=direct_cost_evidence,reviewed_by=actor)
    result=CommercialSettlementM15.objects.create(agreement=row,movement=movement,zero_advance=zero_advance,tax_movement=tax_movement,direct_cost_movement=cost_movement,
        delivery_sha256=delivery,amount_kobo=amount,tax_kobo=tax,direct_cost_kobo=cost+processing_fee,eligible_net_kobo=eligible,commission_kobo=reward)
    if reward:
        from .financial_core_m14 import create_accrual
        from .policy_invalidation_m09_r33 import programme_ready
        create_accrual(category='commercial_commission',beneficiary=row.lead.appointment.user,
            source_key=f'commercial-settlement:{result.pk}',source_type='commercial_settlement',source_id=result.pk,
            amount_kobo=reward,policy=row.policy,appointment=row.lead.appointment,
            university=row.lead.appointment.university,occurred_at=posted_at,
            cash_eligible=not zero_advance and programme_ready('unified_withdrawals',posted_at),metadata={'contract_id':row.pk,'settlement_id':result.pk,'rate_bps':row.rate_bps,'eligible_net_kobo':eligible,'tax_kobo':tax,'direct_cost_kobo':cost+processing_fee,'provider_fee_kobo':processing_fee},
            existing_journal=journal)
    if advance:
        from cwic.services import record_event
        record_event(key=journal.reference,kind=EARN,payload={'advance':advance.pk,'agreement':row.pk,'settlement':result.pk,'journal':journal.pk})
        state(row)
    audit('commercial_collection_posted',{'settlement':result.pk,'contract':row.pk,'gross_kobo':amount,'eligible_net_kobo':eligible,'tax_kobo':tax,'direct_cost_kobo':cost,'commission_kobo':reward,'actor':str(actor.pk)});return result


@transaction.atomic
def refund(actor,settlement_id,statement_id,evidence,attested,*,opay_case_id=None):
    gate(actor);lock()
    row=CommercialSettlementM15.objects.select_for_update(of=('self',)).select_related('agreement','movement__statement','zero_advance').get(pk=settlement_id)
    from .m15_receipt_r87 import settlement_context
    original,original_evidence=settlement_context(row)
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    from .commercial_advance_r66 import advance_rows
    from .opay_commercial_reversal_m51a import require_m15_debit
    source=advance_rows(row.agreement).filter(payload__movement=row.movement_id).first() if row.movement_id else row.zero_advance
    if source:require_m15_debit(source,line,evidence,opay_case_id)
    else:
        from .commercial_advance_r66 import bound
        from .campaign_checkout_r66 import intent
        c=bound(row.agreement_id)
        i=intent(c.payload['identity']) if c else None
        if opay_case_id is not None or (i and i.payload.get('provider')=='opay'):raise ValueError('Original M15 advance required')
    if attested is not True:raise ValueError('Independent bank refund review required')
    check(actor,line.bank_reference,line.occurred_at,evidence);documents(row.agreement.contract_sha256,row.delivery_sha256,original_evidence,evidence)
    existing=CommercialRefundM15.objects.filter(movement__statement=line).select_related('movement').first()
    if existing:
        if existing.movement.kind!='commercial_refund_m15':raise ValueError('Replay original grouped reversal')
        if existing.settlement_id!=row.pk or existing.movement.evidence_sha256!=evidence:raise ValueError('Refund already allocated differently')
        return existing
    if line.signed_kobo>=0 or line.occurred_at<original.occurred_at or not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Exact unmatched refund debit after collection required')
    from .m15_refund_time_r86 import no_later_refund
    if not no_later_refund(row,line.occurred_at):raise ValueError('Refund predates previous allocation')
    from .commercial_advance_r66 import advance_rows,state,EARN
    if advance_rows(row.agreement).exists():
        state(row.agreement)
        from cwic.models import DomainEvent,JournalEntry
        earned=DomainEvent.objects.get(kind=EARN,payload__settlement=row.pk)
        if line.occurred_at<JournalEntry.objects.get(pk=earned.payload['journal']).occurred_at:raise ValueError('Recognized refund predates recognition')
    from .campaign_finance_r65 import evidence as unique_evidence
    unique_evidence(evidence)
    totals=row.refunds.aggregate(amount=Sum('amount_kobo'),commission=Sum('commission_reversed_kobo'))
    ledger=RewardLedgerEntryM14.objects.filter(source_key=f'commercial-settlement:{row.pk}').first()
    prior_refund=totals['amount'] or 0;prior_commission=totals['commission'] or 0;refund_amount=-line.signed_kobo
    preview_reverse=row.commission_kobo*(prior_refund+refund_amount)//row.amount_kobo-prior_commission
    paid=0
    if row.commission_kobo and not ledger:raise ValueError('Original commission liability missing')
    if ledger and preview_reverse:
        from .financial_core_m14 import reversal_receivable_amount
        paid=reversal_receivable_amount(ledger,preview_reverse)
    reverse,lines=refund_lines(row.amount_kobo,row.commission_kobo,prior_refund,prior_commission,refund_amount,paid_kobo=min(paid,preview_reverse))
    journal=post_journal(reference=f'm15-commercial-refund:{line.pk}',occurred_at=line.occurred_at,description='Reviewed commercial refund and commission liability/receivable reversal',lines=lines)
    movement=BankMovement055m.objects.create(statement=line,journal=journal,kind='commercial_refund_m15',evidence_sha256=evidence,reviewed_by=actor)
    result=CommercialRefundM15.objects.create(settlement=row,movement=movement,amount_kobo=-line.signed_kobo,commission_reversed_kobo=reverse)
    if ledger and reverse:
        from .financial_core_m14 import reverse_accrual
        reverse_accrual(ledger,reverse,f'commercial-refund:{result.pk}',
            'Verified commercial contract refund; paid portion becomes receivable',existing_journal=journal)
    if advance_rows(row.agreement).exists():state(row.agreement)
    audit('commercial_refund_posted',{'refund':result.pk,'settlement':row.pk,'commission_reversed_kobo':reverse,'actor':str(actor.pk)});return result


def liability(user):
    rows=CommercialSettlementM15.objects.filter(agreement__lead__appointment__user=user)
    gross=rows.aggregate(n=Sum('commission_kobo'))['n'] or 0
    reversed_amount=CommercialRefundM15.objects.filter(settlement__in=rows).aggregate(n=Sum('commission_reversed_kobo'))['n'] or 0
    from .financial_core_m14 import activation_for, _entry_net, _allocated
    ledger_rows=RewardLedgerEntryM14.objects.filter(beneficiary=user,category='commercial_commission',cash_eligible=True)
    booked=ledger_rows.aggregate(n=Sum('amount_kobo'))['n'] or 0
    withdrawable=0
    if activation_for('unified_withdrawals'):
        for entry in ledger_rows:
            withdrawable += max(0,_entry_net(entry)-_allocated(entry))
    return {'booked_kobo':gross,'ledger_booked_kobo':booked,'reversed_kobo':reversed_amount,'outstanding_kobo':gross-reversed_amount,
            'withdrawable_kobo':withdrawable,'withdrawal_integration_available':bool(activation_for('unified_withdrawals'))}
