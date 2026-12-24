from django.db import transaction
from django.utils import timezone
from django.db.models import Sum
from .models import BankStatementLine,BankSettlement,FinanceClose,FinanceCloseHistory,JournalLine
from .finance_rules054 import bank_rows,balance_sheet
from .finance053 import check,financial_report
from .finance_rules053 import summarize

@transaction.atomic
def import_statement(actor,raw):
    if not actor.is_active or not actor.is_superuser:raise PermissionError('Owner required')
    rows=bank_rows(raw);now=timezone.now();created=0
    lock,_=FinanceClose.objects.get_or_create(pk=1);lock=FinanceClose.objects.select_for_update().get(pk=lock.pk)
    if lock.closed_before and any(r['occurred_at']<lock.closed_before and not BankStatementLine.objects.filter(fingerprint=r['fingerprint']).exists() for r in rows):raise ValueError('New historical bank records require closed-period review')
    if any(r['occurred_at']>now for r in rows):raise ValueError('Future bank movement')
    for row in rows:
        _,new=BankStatementLine.objects.get_or_create(fingerprint=row['fingerprint'],defaults=dict(row,imported_by=actor));created+=int(new)
    return {'imported':created,'duplicates':len(rows)-created}

@transaction.atomic
def match_statement(limit=100):
    if type(limit) is not int or not 1<=limit<=500:raise ValueError('Invalid batch')
    # Only exact, unambiguous reference + net amount matches, never create money entries.
    from accounts.models import CampusBusinessSettings
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    result={'matched':0,'ambiguous':0}
    from django.db.models import Exists,OuterRef
    from .accounting055m import unmatched
    q=unmatched(BankStatementLine.objects.filter(signed_kobo__gt=0)).annotate(candidate=Exists(BankSettlement.objects.filter(commercial_batch_movement__isnull=True,provider_clearing_batch__isnull=True,bank_reference=OuterRef('bank_reference'),net_kobo=OuterRef('signed_kobo')))).filter(candidate=True)
    for line in q.select_for_update().order_by('pk')[:limit]:
        if not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():continue
        targets=list(BankSettlement.objects.select_for_update().filter(commercial_batch_movement__isnull=True,provider_clearing_batch__isnull=True,bank_reference=line.bank_reference,net_kobo=line.signed_kobo)[:2])
        if len(targets)!=1 or BankStatementLine.objects.filter(settlement=targets[0]).exists() or BankStatementLine.objects.filter(bank_reference=line.bank_reference,signed_kobo=line.signed_kobo).count()!=1:
            result['ambiguous']+=1;continue
        # Bank posting may differ from provider settlement date, but not by more than seven days.
        if abs((targets[0].settled_at-line.occurred_at).total_seconds())>7*86400:result['ambiguous']+=1;continue
        line.settlement=targets[0];line.save(update_fields=['settlement']);result['matched']+=1
        from django.conf import settings
        if getattr(settings,'CW_M14_FINANCIAL_CORE_ENABLED',False):
            try:
                from accounts.settled_evidence_m13 import capture_system
                capture_system('paystack',targets[0].pk)
            except Exception as exc:
                from .services import record_event
                record_event(key=f'm13-evidence-review:paystack:{targets[0].pk}',kind='finance.reward_evidence_capture_review',payload={'provider':'paystack','settlement':targets[0].pk,'error_type':type(exc).__name__})
    return result

@transaction.atomic
def close_period(actor,boundary,evidence):
    check(actor,'period close',boundary,evidence)
    from .finance055k import source_evidence
    source_evidence(evidence)
    lock,_=FinanceClose.objects.get_or_create(pk=1);lock=FinanceClose.objects.select_for_update().get(pk=lock.pk)
    if lock.closed_before and boundary<=lock.closed_before:raise ValueError('Close boundary must move forward')
    from .accounting055m import unmatched,check_close_proof
    if unmatched(BankStatementLine.objects.filter(occurred_at__lt=boundary)).exists():raise ValueError('Unmatched bank movements require review')
    check_close_proof(boundary,lock.closed_before)
    rows=JournalLine.objects.filter(entry__occurred_at__lt=boundary).values('account').annotate(d=Sum('debit_kobo'),c=Sum('credit_kobo')).values_list('account','d','c')
    summary=summarize(rows)
    if not summary['balanced'] or summary['unclassified_accounts']:raise ValueError('Ledger is not balanced/classified')
    FinanceCloseHistory.objects.create(closed_before=boundary,actor=actor,evidence_sha256=evidence)
    lock.closed_before=boundary;lock.save(update_fields=['closed_before','updated_at']);return {'closed_before':boundary.isoformat()}

def statements(start,end):
    from .snapshot055l import financial_snapshot
    with financial_snapshot() as consistent:
        report=_statements(start,end)
        report['consistent_database_snapshot']=consistent
        return report

def _statements(start,end):
    report=financial_report(start,end)
    report['balance_sheet']=balance_sheet(report['closing'])
    report['income_statement']={k:report['period'][k] for k in ('revenue_kobo','expenses_kobo','surplus_kobo')}
    # Bank cash movement is actual ledger activity, not a complete statutory cash flow.
    from .accounting055m import unmatched
    report['statement_unmatched_count']=unmatched(BankStatementLine.objects.filter(occurred_at__gte=start,occurred_at__lt=end)).count()
    from itertools import groupby
    from .finance_rules055k import cash_flow
    entries=JournalLine.objects.filter(entry__occurred_at__gte=start,entry__occurred_at__lt=end,entry_id__in=JournalLine.objects.filter(account='bank',entry__occurred_at__gte=start,entry__occurred_at__lt=end).values('entry_id')).order_by('entry_id').values_list('entry_id','account','debit_kobo','credit_kobo').iterator(chunk_size=1000)
    report['cash_flow']=cash_flow(([(a,d,c) for _,a,d,c in rows] for _,rows in groupby(entries,key=lambda r:r[0])))
    from .finance_rules055l import cash_reconciliation
    closing=report['closing']['balances_kobo'].get('bank',0)
    movement=report['cash_flow']['net_kobo']
    initial=JournalLine.objects.filter(account='bank',entry__occurred_at__lt=start).aggregate(d=Sum('debit_kobo'),c=Sum('credit_kobo'))
    report['cash_reconciliation']=cash_reconciliation((initial['d'] or 0)-(initial['c'] or 0),closing,movement)
    return report
