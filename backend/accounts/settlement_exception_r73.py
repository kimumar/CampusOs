"""Owner exception queue. Uncertain money stays unmatched, never fabricated.
Resolution is derived only from a validated exact bank batch, not a close button.
"""
from django.db import transaction
from django.utils import timezone
from cwic.models import BankStatementLine,DomainEvent
from cwic.accounting055m import unmatched
from cwic.finance055k import source_evidence
from . import campaigns_r64 as svc
from .business_m09 import owner
from .campaign_rules_r64 import text
from .business_rules_m09 import integer

@transaction.atomic
def hold(actor,statement_id,provider_id,evidence,reason):
    owner(actor);svc.lock();line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    if line.signed_kobo==0 or not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Unmatched nonzero settlement required')
    source_evidence(evidence);integer(provider_id,1,2**63-1)
    return svc.append('settlement_exception',str(line.pk),{'statement':line.pk,'provider_id':provider_id,'evidence':evidence,'reason':text(reason,600),'net_kobo':line.signed_kobo,'recorded_at':timezone.now().isoformat()},actor)


@transaction.atomic
def hold_zero(actor,provider_id,evidence,reason,occurred_at=None):
    """Record a provider-confirmed zero payout, not an artificial bank statement."""
    owner(actor);svc.lock();source_evidence(evidence);integer(provider_id,1,2**63-1)
    from .campaign_provider_batch_r68 import readback
    from .campaign_settlement_r67 import BATCH
    snapshot=readback(provider_id,allow_subscriptions=True,allow_deductions=True,occurred_at=occurred_at)
    if snapshot['net']!=0 or not snapshot.get('deducted') or DomainEvent.objects.filter(kind=BATCH,payload__provider_batch__id=provider_id).exists():raise ValueError('Unallocated provider-confirmed zero payout required')
    return svc.append('settlement_exception','zero:'+str(provider_id),{'statement':None,'provider_id':provider_id,'evidence':evidence,'reason':text(reason,600),'net_kobo':0,'provider_snapshot':snapshot,'recorded_at':timezone.now().isoformat()},actor)


def queue(*,exhaustive=False):
    from .campaign_settlement_r67 import BATCH,validate_batch
    from django.core.exceptions import ObjectDoesNotExist
    result=[]
    from django.db.models import OuterRef,Subquery
    q=DomainEvent.objects.filter(kind=svc.PREFIX+'settlement_exception')
    latest=q.filter(payload__identity=OuterRef('payload__identity')).order_by('-pk').values('pk')[:1]
    q=q.filter(pk=Subquery(latest)).order_by('-pk')
    rows=q.iterator(chunk_size=100) if exhaustive else q[:100]
    for row in rows:
        p=row.payload;state='Unmatched — assisted review'
        if p.get('statement') is None:
            try:
                b=DomainEvent.objects.filter(kind=BATCH,payload__provider_batch__id=p['provider_id']).first()
                state='Zero payout — non-bank clearing review required'
                if b:
                    if not b.payload.get('zero_clearing') or b.payload['provider_batch']!=p['provider_snapshot']:raise ValueError('Zero exception identity conflict')
                    validate_batch(b);state='Reconciled — validated non-bank clearing'
            except (ValueError,TypeError,KeyError,ObjectDoesNotExist):state='Conflicting zero evidence — review required'
            result.append({**p,'state':state});continue
        try:
            b=DomainEvent.objects.filter(kind=BATCH,key=f'r67-campaign-batch:{p["statement"]}').first()
            if b:
                m=validate_batch(b)
                if m.statement.signed_kobo!=p['net_kobo'] or (b.payload.get('provider_batch') or {}).get('id')!=p['provider_id']:raise ValueError('Exception identity conflict')
                state='Reconciled — validated batch'
            elif not unmatched(BankStatementLine.objects.filter(pk=p['statement'])).exists():state='Allocated outside commercial batch — review required'
        except (ValueError,TypeError,KeyError,ObjectDoesNotExist):state='Conflicting evidence — review required'
        result.append({**p,'state':state})
    return result
