"""Read-only presentation of allocated versus unresolved provider deductions."""
from cwic.models import DomainEvent,PaymentReversal055k,SettlementReversal055m,BankDebitReview055l
from .split_case_rules_r74 import remaining

def progress(case):
    total=case.snapshot.get('amount_kobo')
    if type(total) is not int or total<=0:return {'case':case.pk,'status':'No final amount','allocated':None,'remaining':None}
    try:
        if case.snapshot.get('commercial_campaign'):
            from .campaign_finance_r65 import POSTING
            from .grouped_reversal_r72 import case_parts
            parts=case_parts(case)+[(x.payload.get('batch') or x.key,x.payload['amount_kobo']) for x in DomainEvent.objects.filter(kind=POSTING,payload__provider_case=case.pk)]
        else:
            from .netted_cases_r73 import KIND
            parts=[(x.payload['batch'],x.payload['amount']) for x in DomainEvent.objects.filter(kind=KIND,payload__case=case.pk)]
            rev=PaymentReversal055k.objects.filter(reference=f'paystack:{case.kind}:{case.provider_id}').first()
            if rev and (SettlementReversal055m.objects.filter(reversal=rev).exists() or BankDebitReview055l.objects.filter(reversal=rev).exists()):parts.append(('legacy-bank-match',total))
        left=remaining(total,parts)
        return {'case':case.pk,'status':'Awaiting allocation' if left else 'Allocated (reconciliation audit separate)','allocated':total-left,'remaining':left}
    except (ValueError,KeyError,TypeError):return {'case':case.pk,'status':'Allocation conflict — review required','allocated':None,'remaining':None}
