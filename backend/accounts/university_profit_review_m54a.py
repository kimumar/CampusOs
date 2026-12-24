"""Owner-only monthly journal allocation review, using existing finance records.
No liability or payout is posted; the methodology and canonical settlement-to-
university coverage are not yet accepted under OWNER1.
"""
import hashlib
import json
from django.utils import timezone
from cwic.models import JournalLine, FinanceClose, FinanceAttachment, University
from cwic.snapshot055l import financial_snapshot
from cwic.finance_rules053 import REVENUE, EXPENSES
from cwic.finance054 import _statements
from cwic.finance055k import source_evidence
from .business_m09 import owner
from .university_profit_rules_m54a import monthly_period, allocate_review, MAX_LINES


def review(actor, start, end, *, allocation_json=None, methodology_sha256=None, expected_inventory=None):
    owner(actor)
    start,end=monthly_period(start,end,timezone.now())
    with financial_snapshot() as consistent:
        if not consistent:raise ValueError('Independent consistent financial snapshot required')
        close=FinanceClose.objects.filter(pk=1).first()
        if not close or not close.closed_before or close.closed_before<end:raise ValueError('Close the accounting month before allocation review')
        report=_statements(start,end)
        if not report['period']['balanced'] or report['period']['unclassified_accounts'] or report['statement_unmatched_count']:
            raise ValueError('Reconcile unbalanced, unclassified or unmatched financial evidence first')
        rows=list(JournalLine.objects.filter(entry__occurred_at__gte=start,entry__occurred_at__lt=end,
            account__in=REVENUE|EXPENSES).order_by('pk').values_list('pk','account','debit_kobo','credit_kobo','entry__reference')[:MAX_LINES+1])
        if len(rows)>MAX_LINES:raise ValueError('Month exceeds bounded review; no incomplete total displayed')
        lines=[r[:4] for r in rows]
        uni=list(University.objects.order_by('pk').values_list('pk','name')[:2001])
        if len(uni)>2000:raise ValueError('University registry exceeds review bound')
        # A stale university registry is just as unsafe as a stale journal.
        digest=hashlib.sha256(json.dumps([start.isoformat(),end.isoformat(),rows,uni],separators=(',',':')).encode()).hexdigest()
        result={'month':start.date().isoformat(),'inventory_sha256':digest,'journal_lines':rows,
            'universities':uni,'accounting':report['income_statement'],'allocation':None,
            'methodology_sha256':None,'payout_authorized':False,
            'warning':'Accounting allocation only. Canonical settled revenue attribution, actual cost and tax methodology, separately approved reserve and owner acceptance are required before any new obligation.'}
        if allocation_json is None:return result
        if expected_inventory!=digest:raise ValueError('Journal inventory changed; reload')
        if not isinstance(allocation_json,str) or len(allocation_json)>1048576:raise ValueError('Bounded allocation JSON required')
        if not isinstance(methodology_sha256,str) or len(methodology_sha256)!=64:raise ValueError('Documented allocation methodology required')
        source_evidence(methodology_sha256)
        if not FinanceAttachment.objects.filter(sha256=methodology_sha256,uploaded_by=actor).exists():raise ValueError('Owner-uploaded methodology evidence required')
        def strict_object(pairs):
            obj={}
            for k,v in pairs:
                if k in obj:raise ValueError('Duplicate allocation field')
                obj[k]=v
            return obj
        try:parsed=json.loads(allocation_json,object_pairs_hook=strict_object)
        except (RecursionError,OverflowError) as exc:raise ValueError('Invalid allocation structure') from exc
        allocation=allocate_review(lines,parsed,[x[0] for x in uni])
        for k in ('revenue_kobo','expenses_kobo'):
            if sum(r[k] for r in allocation['rows'])!=report['income_statement'][k]:raise ValueError('Allocation does not reconcile to the existing income statement')
        version=hashlib.sha256(json.dumps({'schema':1,'inventory_sha256':digest,'methodology_sha256':methodology_sha256,'allocation':parsed},sort_keys=True,separators=(',',':')).encode()).hexdigest()
        result.update(allocation=allocation,methodology_sha256=methodology_sha256,allocation_version_sha256=version)
        return result


def bank_inventory(actor,start,end):
    """Owner-only, bounded bank-backed subscription receipt attribution.

    Enumerate actual linked bank credits independently of reward snapshots.
    Itemised provider-only events and non-bank offsets are not bank cash. No
    new ledger, reward, journal, provider call or inferred university mapping.
    Commercial revenue, refund-period and cost allocation remain separate.
    """
    from django.db.models import Q
    from cwic.models import BankSettlementPayment, BankStatementLine
    from .models import GoogleSettlementAllocationM01, SettledPaymentEvidenceM13
    from .payment_guard034 import is_opay_reference
    from .financial_core_m14 import _verify_evidence, _receipt_for_evidence
    from .university_profit_rules_m54a import bank_subscription_attribution
    owner(actor)
    start,end=monthly_period(start,end,timezone.now())
    with financial_snapshot() as consistent:
        if not consistent:raise ValueError('Independent consistent financial snapshot required')
        close=FinanceClose.objects.filter(pk=1).first()
        if not close or not close.closed_before or close.closed_before<end:raise ValueError('Close the accounting month before bank attribution review')
        pay=list(BankSettlementPayment.objects.filter(
            Q(settlement_id__in=BankStatementLine.objects.filter(occurred_at__gte=start,occurred_at__lt=end,settlement__isnull=False).values('settlement_id'))|
            Q(settlement__commercial_batch_movement__statement__occurred_at__gte=start,settlement__commercial_batch_movement__statement__occurred_at__lt=end),
            settlement__provider_clearing_batch__isnull=True
        ).order_by('pk').values_list('payment_id','payment__external_reference','settlement_id')[:MAX_LINES+1])
        google=list(GoogleSettlementAllocationM01.objects.filter(movement__statement__occurred_at__gte=start,movement__statement__occurred_at__lt=end).order_by('pk').values_list('order_id','movement_id')[:MAX_LINES+1])
        expected=[('opay' if is_opay_reference(ref) else 'paystack',source,settlement) for source,ref,settlement in pay]+[('google',source,settlement) for source,settlement in google]
        if len(expected)>MAX_LINES:raise ValueError('Month exceeds bounded bank attribution review')
        # Query bounded month, rather than large SQL IN lists. Provider-only
        # evidence is deliberately not counted as bank cash.
        captured=list(SettledPaymentEvidenceM13.objects.filter(bank_at__gte=start,bank_at__lt=end).order_by('pk')[:MAX_LINES+1])
        if len(captured)>MAX_LINES:raise ValueError('Month exceeds bounded evidence review')
        wanted={(p,s):b for p,s,b in expected};rows=[];excluded=0
        for evidence in captured:
            if (evidence.provider,evidence.source_id) not in wanted:
                excluded+=1;continue
            if evidence.settlement_id!=wanted[(evidence.provider,evidence.source_id)]:raise ValueError('Canonical settlement identity mismatch')
            _verify_evidence(evidence,read_only=True);_receipt_for_evidence(evidence)
            rows.append({k:getattr(evidence,k) for k in ('provider','source_id','settlement_id','gross_kobo','net_kobo','bank_at','university_id','membership_verified_at','campus_attribution_verified')})
        result=bank_subscription_attribution(expected,rows,start,end)
        # Bind results to exact reviewed identities, values and period; no user
        # identifiers or private provider references appear in owner output.
        digest=hashlib.sha256(json.dumps([start.isoformat(),end.isoformat(),expected,rows],default=lambda x:x.isoformat(),sort_keys=True,separators=(',',':')).encode()).hexdigest()
        from .subscription_reversal_inventory_r351 import period_inventory
        result['web_reversal_postings']=period_inventory(start,end)
        result.update(inventory_sha256=digest,month=start.date().isoformat(),non_bank_or_unlinked_snapshots_excluded=excluded,
                      warning='Bank-backed subscription receipts only; not eligible university profit. Commercial settlements, period-specific refunds, actual attributable costs, shared costs, taxes, reserve and approved beneficiary methodology remain required. No payout.')
        return result


def commercial_inventory(actor,start,end):
    """Read-only reconciliation of each commercial revenue line to its source.

    Uses recognition/refund journal dates, not the date a model was created
    or the original receipt month. Grouped and zero-clearing reversals use
    the existing reviewed reversal validator. No presumed campus allocation.
    """
    from cwic.models import BankMovement055m, DomainEvent
    from django.db.models import Sum
    from .models import CommercialSettlementM15, CommercialRefundM15, RewardLedgerEntryM14
    from .commercial_advance_r66 import EARN, state, advance_rows
    from .grouped_reversal_r72 import validated_part
    from .commercial_reversal_r68 import KIND
    from .m15_refund_time_r86 import refund_time
    from .m15_receipt_r87 import settlement_context
    from .commercial_collection_rules_m15 import collection_lines, refund_lines
    from .university_profit_rules_m54a import commercial_journal_attribution
    import re
    from datetime import timedelta
    owner(actor)
    start,end=monthly_period(start,end,timezone.now())
    with financial_snapshot() as consistent:
        if not consistent:raise ValueError('Independent consistent financial snapshot required')
        close=FinanceClose.objects.filter(pk=1).first()
        if not close or not close.closed_before or close.closed_before<end:raise ValueError('Close the accounting month before commercial attribution review')
        report=_statements(start,end)
        if not report['period']['balanced'] or report['period']['unclassified_accounts'] or report['statement_unmatched_count']:
            raise ValueError('Reconcile accounting evidence before commercial attribution')
        lines=list(JournalLine.objects.filter(account='commercial_revenue',entry__occurred_at__gte=start,entry__occurred_at__lt=end).select_related('entry').order_by('pk')[:MAX_LINES+1])
        if len(lines)>MAX_LINES:raise ValueError('Month exceeds bounded commercial review')
        witnesses=[];inventory=[];validated=set()
        def check_agreement(agreement):
            if agreement.pk not in validated:
                source_evidence(agreement.contract_sha256)
                if advance_rows(agreement).exists():state(agreement)
                validated.add(agreement.pk)
        for line in lines:
            j=line.entry;ref=j.reference;inventory.append((line.pk,j.pk,line.debit_kobo,line.credit_kobo))
            if line.credit_kobo:
                kind='earned'
                if re.fullmatch(r'r66-advance-earn:[0-9]+',ref):
                    event=DomainEvent.objects.get(kind=EARN,key=ref)
                    row=CommercialSettlementM15.objects.select_related('agreement__lead__appointment').get(pk=event.payload['settlement'])
                    if event.payload['journal']!=j.pk or event.payload['agreement']!=row.agreement_id:raise ValueError('Commercial recognition source conflict')
                    check_agreement(row.agreement)
                    if not advance_rows(row.agreement).exists():raise ValueError('Recognition advance missing')
                elif re.fullmatch(r'm15-commercial:[0-9]+:[0-9]+',ref):
                    m=BankMovement055m.objects.select_related('statement').get(journal=j,kind='commercial_collection_m15')
                    row=CommercialSettlementM15.objects.select_related('agreement__lead__appointment','movement__statement').get(movement=m,zero_advance__isnull=True)
                    check_agreement(row.agreement)
                    ctx,evidence=settlement_context(row);source_evidence(evidence)
                    reward,expected=collection_lines(row.amount_kobo,row.agreement.rate_bps,row.eligible_net_kobo)
                    if ref!=f'm15-commercial:{row.agreement_id}:{ctx.pk}' or ctx.occurred_at!=j.occurred_at or ctx.signed_kobo!=row.amount_kobo or reward!=row.commission_kobo or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(expected):raise ValueError('Direct commercial journal source conflict')
                else:raise ValueError('Unresolved commercial recognition journal')
                source_evidence(row.delivery_sha256);amount=row.amount_kobo;settled=row
            else:
                kind='refund'
                if re.fullmatch(r'm15-commercial-refund:[0-9]+',ref):
                    m=BankMovement055m.objects.select_related('statement').get(journal=j,kind='commercial_refund_m15')
                    row=CommercialRefundM15.objects.select_related('settlement__agreement__lead__appointment','movement__statement').get(movement=m,provider_case__isnull=True,zero_batch__isnull=True)
                    if ref!=f'm15-commercial-refund:{m.statement_id}' or m.statement.signed_kobo!=-row.amount_kobo:raise ValueError('Direct refund source conflict')
                    source_evidence(m.evidence_sha256)
                    original=row.settlement;ctx,evidence=settlement_context(original);source_evidence(evidence);source_evidence(original.delivery_sha256)
                    if j.occurred_at<ctx.occurred_at:raise ValueError('Refund predates original commercial receipt')
                    prior=original.refunds.filter(pk__lt=row.pk).aggregate(n=Sum('amount_kobo'),r=Sum('commission_reversed_kobo'))
                    ledger=RewardLedgerEntryM14.objects.filter(source_key=f'commercial-settlement:{original.pk}').first()
                    rv=ledger.reversals.filter(source_key=f'commercial-refund:{row.pk}').first() if ledger else None
                    reverse,expected=refund_lines(original.amount_kobo,original.commission_kobo,prior['n'] or 0,prior['r'] or 0,row.amount_kobo,rv.receivable_kobo if rv else 0)
                    if (original.commission_kobo and not ledger) or reverse!=row.commission_reversed_kobo or bool(rv)!=bool(reverse) or (rv and (rv.amount_kobo!=reverse or rv.journal_entry_id!=j.pk)) or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(expected):raise ValueError('Direct commercial refund journal conflict')
                else:
                    match=re.fullmatch(r'r72-case-part:([0-9]+):([0-9]+)(?::([0-9]+))?',ref)
                    if not match:raise ValueError('Unresolved commercial refund journal')
                    case,advance,_batch=map(lambda x:int(x) if x else None,match.groups())
                    events=list(DomainEvent.objects.filter(kind=KIND,payload__case=case,payload__parts__isnull=False).order_by('pk')[:MAX_LINES+1])
                    if len(events)>MAX_LINES:raise ValueError('Reversal evidence exceeds review bound')
                    parts=[(e,p) for e in events for p in e.payload['parts'] if p['journal']==j.pk and p['kind']=='refund' and p['advance']==advance]
                    if len(parts)!=1:raise ValueError('Missing or duplicate commercial reversal witness')
                    event,part=parts[0]
                    row=CommercialRefundM15.objects.select_related('settlement__agreement__lead__appointment','movement__statement','zero_batch').get(pk=part['source'],provider_case_id=case if event.payload.get('case_bound_refunds') else None)
                    if event.payload['agreement']!=row.settlement.agreement_id or part['amount']!=row.amount_kobo:raise ValueError('Commercial reversal allocation conflict')
                    _,canonical=validated_part(row.settlement.agreement,'refund',row.pk,case)
                    if canonical.pk!=j.pk:raise ValueError('Commercial reversal journal mismatch')
                if refund_time(row)!=j.occurred_at:raise ValueError('Commercial refund period mismatch')
                settled=row.settlement;check_agreement(settled.agreement);amount=row.amount_kobo
            witnesses.append({'line_id':line.pk,'journal_id':j.pk,'kind':kind,'source_id':row.pk,'agreement_id':settled.agreement_id,'referral_university_id':settled.agreement.lead.appointment.university_id,'amount_kobo':amount})
        result=commercial_journal_attribution(inventory,witnesses)
        result.update(month=start.date().isoformat(),inventory_sha256=hashlib.sha256(json.dumps([start.isoformat(),end.isoformat(),inventory,witnesses],sort_keys=True,separators=(',',':')).encode()).hexdigest(),warning='Commercial recognition and refund journal only. Referral university is not eligible-profit attribution. Actual costs, taxes, reserves and beneficiary methodology require separate review. No payout.')
        return result


def cost_inventory(actor,start,end):
    """Actual bank expense and reviewed tax assessment evidence, by posting period.

    Other cost types are explicitly unresolved here, not silently omitted from
    the P&L or presumed zero. No shared-cost weighting or new reserve is chosen.
    """
    from cwic.models import ExpenseEvidence, BankDebitReview055l, BankMovement055m, FinancialAdjustment055k
    from cwic.finance_rules053 import EXPENSE_ACCOUNTS, expense_lines
    from .models import CommercialSettlementM15
    from .university_profit_rules_m54a import cost_evidence_inventory
    from .reward_cost_evidence_r350 import reward_cost_witness
    import re
    from datetime import timedelta
    owner(actor)
    start,end=monthly_period(start,end,timezone.now())
    with financial_snapshot() as consistent:
        if not consistent:raise ValueError('Independent consistent financial snapshot required')
        close=FinanceClose.objects.filter(pk=1).first()
        if not close or not close.closed_before or close.closed_before<end:raise ValueError('Close the accounting month before cost review')
        report=_statements(start,end)
        if not report['period']['balanced'] or report['period']['unclassified_accounts'] or report['statement_unmatched_count']:raise ValueError('Reconcile financial evidence before cost review')
        lines=list(JournalLine.objects.filter(account__in=EXPENSES,entry__occurred_at__gte=start,entry__occurred_at__lt=end).select_related('entry').order_by('pk')[:MAX_LINES+1])
        if len(lines)>MAX_LINES:raise ValueError('Month exceeds bounded cost review')
        inventory=[];witnesses=[]
        for line in lines:
            j=line.entry;ref=j.reference;account=line.account;amount=line.debit_kobo-line.credit_kobo;kind='unresolved';ident=None
            if amount>0 and account in EXPENSE_ACCOUNTS and re.fullmatch(r'expense:[0-9]+',ref):
                row=ExpenseEvidence.objects.get(pk=int(ref.split(':')[1]));source_evidence(row.evidence_sha256)
                if row.account!=account or row.amount_kobo!=amount or row.paid_at!=j.occurred_at or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(expense_lines(account,amount)):raise ValueError('Recorded expense journal conflict')
                review=BankDebitReview055l.objects.select_related('statement').filter(expense=row).first()
                if review:
                    source_evidence(review.evidence_sha256)
                    if review.statement.signed_kobo!=-amount or abs(review.statement.occurred_at-row.paid_at)>timedelta(days=7):raise ValueError('Expense bank evidence conflict')
                    kind='recorded_bank_expense';ident=row.pk
            elif amount>0 and account=='commercial_direct_cost_expense' and re.fullmatch(r'm15-commercial-cost:[0-9]+:[0-9]+',ref):
                m=BankMovement055m.objects.select_related('statement').get(journal=j,kind='commercial_direct_cost_m15');source_evidence(m.evidence_sha256)
                row=CommercialSettlementM15.objects.get(direct_cost_movement=m)
                if ref!=f'm15-commercial-cost:{row.agreement_id}:{m.statement_id}' or m.statement.signed_kobo!=-amount or m.statement.occurred_at!=j.occurred_at or row.direct_cost_kobo<amount or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted([(account,amount,0),('bank',0,amount)]):raise ValueError('Commercial direct cost evidence conflict')
                kind='commercial_direct_cost';ident=m.pk
            elif amount>0 and account=='tax_expense' and ref.startswith('tax-assessment:'):
                row=FinancialAdjustment055k.objects.get(journal=j);source_evidence(row.evidence_sha256)
                if ref!='tax-assessment:'+row.reference.removeprefix('tax:') or not row.reference.startswith('tax:') or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted([('tax_expense',amount,0),('tax_payable',0,amount)]):raise ValueError('Tax assessment evidence conflict')
                kind='tax_assessment';ident=row.pk
            elif account=='commission_expense':
                kind,ident=reward_cost_witness(j)
            inventory.append((line.pk,account,line.debit_kobo,line.credit_kobo));witnesses.append({'line_id':line.pk,'account':account,'signed_kobo':amount,'source_kind':kind,'source_id':ident})
        result=cost_evidence_inventory(inventory,witnesses)
        if sum(r['evidenced_kobo']+r['unresolved_kobo'] for r in result['rows'])!=report['income_statement']['expenses_kobo']:raise ValueError('Cost inventory does not reconcile to income statement')
        result.update(month=start.date().isoformat(),inventory_sha256=hashlib.sha256(json.dumps([start.isoformat(),end.isoformat(),inventory,witnesses],sort_keys=True,separators=(',',':')).encode()).hexdigest(),warning='Verified expense sources and unresolved journal amounts; no university weighting, approved reserve or distribution authorization. Tax liability payment is not deducted twice. Reward evidence is journal linkage only; replacement pool accruals and reversals are separately identified, not part of an approved profit basis.')
        return result
