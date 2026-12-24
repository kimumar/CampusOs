"""Reviewed direct commercial provider deductions against a single actual net payout.
No inference of refunds from a bank difference. Each deduction must identify a
fresh independently verified final case and distinct uploaded provider evidence.
"""
import re
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent,ProviderCase055l,JournalEntry
from cwic.finance055k import source_evidence
from cwic.finance053 import check
from . import campaign_finance_r65 as finance,campaigns_r64 as campaigns
from .campaign_reversals_r67 import case_for_post,validate_posting
from .campaign_finance_rules_r65 import project,balances
from .split_case_rules_r74 import portion


def parse(raw):
    if not isinstance(raw,str) or len(raw)>10000:raise ValueError('Invalid deduction list')
    result=[]
    for line in raw.splitlines():
        if not line.strip():continue
        p=[v.strip() for v in line.split(',')]
        if len(p) not in (3,4) or not re.fullmatch(r'[1-9][0-9]{0,18}',p[0]) or not re.fullmatch(r'(0|[1-9][0-9]{0,12})',p[1]) or not re.fullmatch(r'[0-9a-f]{64}',p[2]):raise ValueError('Expected case ID,fee portion kobo,evidence SHA-256')
        if len(p)==4 and not re.fullmatch(r'[1-9][0-9]{0,12}',p[3]):raise ValueError('Explicit positive deducted amount required')
        result.append((int(p[0]),int(p[1]),p[2],*([int(p[3])] if len(p)==4 else [])))
    if len(result)>50 or len({r[0] for r in result})!=len(result) or len({r[2] for r in result})!=len(result):raise ValueError('Unique provider cases and evidence required')
    return sorted(result)


def plan(actor,requested,line,receipt_plans,batch_digest):
    """Run under existing business/statement lock. Prepare all journals before writing any."""
    states={};result=[]
    for item in requested:
        case_id,fee,evidence=item[:3];requested_amount=item[3] if len(item)==4 else None
        if evidence==batch_digest:raise ValueError('Independent case evidence required')
        case=ProviderCase055l.objects.select_for_update().get(pk=case_id);identity=case.snapshot.get('commercial_campaign');c=campaigns.latest('campaign',identity);invoice=finance.contract(identity)
        if not c or not invoice or c.payload.get('agreement') or c.payload['state'] not in ('closed','rejected'):raise ValueError('Closed direct invoice required for deduction')
        case=case_for_post(invoice,case_id);p=case.snapshot
        previous=list(DomainEvent.objects.filter(kind=finance.POSTING,payload__provider_case=case_id))
        if previous and any(x.payload['operation']!='provider_refund_allocate' for x in previous):raise ValueError('Case already recorded as separate bank debit')
        if (case.status=='recorded')!=bool(previous):raise ValueError('Case already recorded elsewhere')
        n=portion(p['amount_kobo'],[(x.payload['batch'],x.payload['amount_kobo']) for x in previous],requested_amount)
        if line.occurred_at<parse_datetime(p['occurred_at']):raise ValueError('Deduction already recorded or predates provider reversal')
        if identity not in states:
            _,ops,last=finance.reconcile(invoice)
            if line.occurred_at<last or any(op=='refund' for op,_,_ in ops):raise ValueError('Historic unlinked refund or chronology requires review')
            if identity in receipt_plans:ops=ops+[receipt_plans[identity]]
            states[identity]=ops
        ops=states[identity];current=balances(invoice.payload['total_kobo'],invoice.payload['prize_kobo'],ops)
        from .group_d_r70 import committed_cash
        if max(committed_cash(invoice.payload['campaign']),sum(a.payload['amount_kobo'] for a in finance.awards(invoice)))+current['prize_refund']+n-fee>invoice.payload['prize_kobo']:raise ValueError('Deduction would consume committed prizes')
        check(actor,line.bank_reference,line.occurred_at,evidence);finance.evidence(evidence)
        newops=ops+[('provider_refund_allocate',n,fee)]
        _,lines=list(project(invoice.payload['total_kobo'],invoice.payload['prize_kobo'],newops))[-1]
        states[identity]=newops
        result.append(({'case':case_id,'campaign':identity,'invoice':invoice.pk,'amount':n,'fee_part':fee,'evidence':evidence,**({'requested_amount':requested_amount} if requested_amount is not None else {})},lines,case))
    return result


def validate(batch,entries,occurred_at):
    """Verify the case, distinct evidence, exact journal and batch mapping without recursive reconcile."""
    rows=batch.payload.get('reversals',[]);seen=set()
    for a in rows:
        source_evidence(a['evidence']);identity=a['campaign'];invoice=finance.contract(identity)
        if not invoice or invoice.pk!=a['invoice'] or a['case'] in seen:raise ValueError('Deduction invoice identity conflict')
        if 'provider_link' in a:
            case=ProviderCase055l.objects.get(pk=a['case']);link=a['provider_link']
            if (not link.get('reviewed') and case.kind!='refund') or link.get('kind','refund')!=case.kind or int(case.provider_id)!=link['id'] or link['amount']!=a['amount'] or link['settlement']!=(batch.payload.get('provider_batch') or {}).get('id'):raise ValueError('Provider refund link mismatch')
        seen.add(a['case']);x=next((e for e in entries if e.payload.get('provider_case')==a['case']),None)
        if not x:raise ValueError('Missing deduction posting')
        p=x.payload
        if p['operation']!='provider_refund_allocate' or p['campaign']!=identity or p['invoice']!=invoice.pk or p['amount_kobo']!=a['amount'] or p['bucket']!=a['fee_part'] or p['evidence']!=a['evidence'] or p['movement'] is not None or parse_datetime(p['occurred_at'])!=occurred_at or x.key!=finance.PREFIX+identity+':deduction:'+str(a['case'])+(f':{batch.pk}' if 'requested_amount' in a else '') or p.get('requested_amount')!=a.get('requested_amount'):raise ValueError('Deduction posting mismatch')
        validate_posting(invoice,x)
        prior=[(e.payload['operation'],e.payload['amount_kobo'],e.payload['bucket']) for e in DomainEvent.objects.filter(kind=finance.POSTING,payload__campaign=identity,pk__lt=x.pk).order_by('pk')]
        _,expected=list(project(invoice.payload['total_kobo'],invoice.payload['prize_kobo'],prior+[('provider_refund_allocate',a['amount'],a['fee_part'])]))[-1]
        j=JournalEntry.objects.get(pk=p['journal'])
        if j.reference!=x.key or j.occurred_at!=occurred_at or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(expected):raise ValueError('Deduction journal mismatch')
