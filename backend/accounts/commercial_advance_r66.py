"""Bank-backed and provider-cleared advances for bound M15 campaigns; no separate wallet or payment ledger.
Legacy delivered collections are untouched. An unrecognized advance can be
returned in independently matched partial debits; a recognized tranche uses the existing M15 refund workflow.
"""
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, BankMovement055m, BankStatementLine, JournalEntry
from cwic.accounting055m import unmatched
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from cwic.services import post_journal, record_event
from .models import CommercialAgreementM15, CommercialSettlementM15, CommercialRefundM15
from .commercial_collection_m15 import gate, lock
from . import campaigns_r64 as campaigns
from .ambassador_prize_rules_r68 import advance_lines
from .campaign_settlement_rules_r67 import allocation
from .business_rules_m09 import integer
from .m15_receipt_r87 import receipt_context,zero_key,earned_for

ADVANCE='finance.commercial_advance_r66'
RETURN='finance.commercial_advance_return_r66'
EARN='finance.commercial_advance_earn_r66'


def bound(agreement_id):
    records=DomainEvent.objects.filter(kind=campaigns.PREFIX+'campaign',payload__agreement=agreement_id).values_list('payload__identity',flat=True).distinct()
    ids=list(records[:2])
    if len(ids)>1:raise ValueError('Agreement bound more than once')
    if not ids:return None
    row=campaigns.latest('campaign',ids[0])
    if not row or row.payload.get('agreement')!=agreement_id:raise ValueError('Agreement binding conflict')
    return row


def _movement(event, kind, lines, amount):
    p=event.payload;m=BankMovement055m.objects.select_related('statement','journal').get(pk=p['movement'])
    source_evidence(p['evidence'])
    if (m.kind!=kind or m.evidence_sha256!=p['evidence'] or m.statement.signed_kobo!=amount or m.statement.pk!=p['statement'] or m.journal.reference!=event.key or m.journal.occurred_at!=m.statement.occurred_at or sorted(m.journal.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(lines)):
        raise ValueError('Advance bank or journal mismatch')
    return m


def advance_rows(agreement):
    return DomainEvent.objects.filter(kind=ADVANCE,payload__agreement=agreement.pk).order_by('pk')


def state(agreement):
    """Fail closed on invalid evidence, unlinked recognition or overlapping receipts."""
    source_evidence(agreement.contract_sha256)
    advances=list(advance_rows(agreement));received=unearned=earned_refunds=0;ids=set();recognized=set();receipt_details=[];provider_ref=None;last_credit=None
    for e in advances:
        p=e.payload;n=p['amount_kobo']
        if type(n) is not int or n<=0 or e.key!=(zero_key(agreement.pk,p['zero_batch']) if p.get('zero_batch') else f'r66-advance:{agreement.pk}:{p["statement"]}'):raise ValueError('Invalid advance identity')
        fee=p.get('provider_fee',0)
        batch=None
        if p.get('batch') is not None:
            from .campaign_settlement_r67 import BATCH
            batch=DomainEvent.objects.get(pk=p['batch'],kind=BATCH)
        grouped_opay=bool(batch and batch.payload.get('opay_report'))
        if p.get('provider_reference'):
            from .campaign_checkout_r66 import billing,settlement_data
            _,invoice=billing(p['campaign']);v=settlement_data(invoice,allow_opay=True,grouped_opay=grouped_opay)
            if invoice.pk!=agreement.pk or v['reference']!=p['provider_reference'] or (received and provider_ref!=v['reference']) or p.get('provider_prior',0)!=received or allocation(v['gross_kobo'],v['fee_kobo'],received,n)!=fee:raise ValueError('Provider advance mismatch')
            provider_ref=v['reference']
        elif fee or provider_ref or p.get('provider_prior',0):raise ValueError('Mixed or unverified provider advance')
        if p.get('batch') is not None:
            from .campaign_settlement_r67 import validate_batch
            m=validate_batch(batch)
            if (m is None)!=bool(p.get('zero_batch')):raise ValueError('Advance source conflicts with batch')
            if not any(x.get('route')=='m15' and x['invoice']==agreement.pk and x['campaign']==p['campaign'] and x['gross']==n and x['fee']==fee for x in batch.payload['allocations']):raise ValueError('M15 batch allocation missing')
        else:
            m=_movement(e,'commercial_advance_r66',advance_lines(n,fee),n-fee)
        if p.get('provider_reference') and v.get('provider')=='opay' and not grouped_opay:
            if p.get('batch') is not None:raise ValueError('OPay grouped settlement unsupported')
            from .opay_bank_m51a import require_statement
            require_statement(v,m.statement,p['evidence'],gross=n)
        at=receipt_context(e).occurred_at;identity=('zero',p['zero_batch']) if p.get('zero_batch') else ('bank',m.pk)
        if p.get('zero_batch') and not p.get('provider_reference'):raise ValueError('Non-bank advance requires verified provider receipt')
        if p.get('provider_reference') and parse_datetime(v['paid_at'])>at:raise ValueError('Provider settlement chronology')
        if at<agreement.signed_at or identity in ids or (p.get('provider_reference') and last_credit and at<last_credit):raise ValueError('Invalid advance chronology')
        last_credit=at;ids.add(identity);received+=n
        returns=list(DomainEvent.objects.filter(kind=RETURN,payload__advance=e.pk).order_by('pk'))
        settlement=earned_for(agreement,e)
        earn=DomainEvent.objects.filter(kind=EARN,key=f'r66-advance-earn:{e.pk}').first()
        subtotal=0;last=at
        if returns:
            from .campaign_settlement_rules_r67 import return_amount
            for ret in returns:
                x=ret.payload;nret=x['amount_kobo']
                if type(nret) is not int or x['agreement']!=agreement.pk or x['advance']!=e.pk or ret.key not in (f'r66-advance-return:{e.pk}',f'r67-advance-return:{e.pk}:{x["statement"]}',f'r72-case-return:{x.get("case")}:{e.pk}'+(f':{x["split_batch"]}' if x.get('split_batch') else '')) or return_amount(n,subtotal,-nret)!=nret:raise ValueError('Conflicting return identity')
                if x.get('case') is not None:
                    from .grouped_reversal_r72 import validated_part
                    _,journal=validated_part(agreement,'return',ret.pk,x['case']);at=journal.occurred_at
                else:at=_movement(ret,'commercial_advance_return_r66',[('deferred_revenue',nret,0),('bank',0,nret)],-nret).statement.occurred_at
                if at<last or (earn and ret.pk>=earn.pk):raise ValueError('Return predates collection or was recorded after recognition')
                last=at;subtotal+=nret
            unearned+=subtotal
        earned_amount=refund_total=0
        if settlement or earn:
            if not settlement or not earn or settlement.agreement_id!=agreement.pk or settlement.amount_kobo!=n-subtotal or earn.payload['settlement']!=settlement.pk or earn.payload['agreement']!=agreement.pk or earn.payload['advance']!=e.pk:raise ValueError('Advance recognition identity conflict')
            source_evidence(settlement.delivery_sha256)
            j=JournalEntry.objects.get(pk=earn.payload['journal']);reward=settlement.commission_kobo
            from .commercial_collection_rules_m15 import collection_lines
            from .advance_residual_r102 import recognition_amount
            earned_amount=recognition_amount(n,[subtotal] if subtotal else [],fee,settlement.amount_kobo)
            if settlement.direct_cost_kobo<fee:raise ValueError('Original processing fee not retained')
            expected_reward,lines=collection_lines(earned_amount,agreement.rate_bps,earned_amount-settlement.tax_kobo-settlement.direct_cost_kobo)
            expected=[('deferred_revenue',d,c) if a=='bank' else (a,d,c) for a,d,c in lines]
            if reward!=expected_reward or settlement.eligible_net_kobo!=earned_amount-settlement.tax_kobo-settlement.direct_cost_kobo or j.reference!=earn.key or j.occurred_at<last or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(expected):raise ValueError('Advance recognition journal mismatch')
            recognized.add(settlement.pk)
            refund_total=settlement.refunds.aggregate(n=Sum('amount_kobo'))['n'] or 0
            if not 0<=refund_total<=earned_amount:raise ValueError('Refund exceeds recognized tranche')
            earned_refunds+=refund_total
        receipt_details.append({'id':e.pk,'amount':n,'unearned_returned':subtotal,'recognized':earned_amount,'earned_refunded':refund_total,'deferred':n-subtotal-earned_amount,'statement':p['statement'],'zero_batch':p.get('zero_batch'),'evidence':p['evidence']})
    from .commercial_reversal_r68 import KIND,validate
    for case in DomainEvent.objects.filter(kind=KIND,payload__agreement=agreement.pk):validate(case,agreement)
    if received>agreement.amount_kobo:raise ValueError('Advance totals exceed agreement')
    if advances and agreement.settlements.exclude(pk__in=recognized).exists():raise ValueError('Mixed legacy and advance collections')
    if DomainEvent.objects.filter(kind__in=(RETURN,EARN),payload__agreement=agreement.pk).exclude(payload__advance__in=[e.pk for e in advances]).exists():raise ValueError('Orphan advance event')
    from .advance_residual_r102 import totals
    return {**totals(received,unearned,sum(agreement.settlements.filter(pk__in=recognized).values_list('amount_kobo',flat=True)),earned_refunds),'count':len(advances),'receipts':receipt_details}


@transaction.atomic
def receive(actor,agreement_id,statement_id,evidence,attested,*,provider=False,provider_gross=None):
    gate(actor);lock();agreement=CommercialAgreementM15.objects.select_for_update().get(pk=agreement_id)
    c=bound(agreement.pk)
    if not c or attested is not True:raise ValueError('Bound reviewed campaign required')
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id);n=line.signed_kobo;fee=0;reference=''
    from .campaign_checkout_r66 import intent,billing,settlement_data
    cid=c.payload['identity']
    key=f'r66-advance:{agreement.pk}:{line.pk}'
    old=DomainEvent.objects.filter(key=key,kind=ADVANCE).first();current=state(agreement)
    if provider:
        _,invoice=billing(cid);v=settlement_data(invoice,allow_opay=True);reference=v['reference']
        n=integer(provider_gross if provider_gross is not None else v['gross_kobo'],1,v['gross_kobo'])
        prior=old.payload.get('provider_prior',0) if old else current['received']
        fee=allocation(v['gross_kobo'],v['fee_kobo'],prior,n)
        from .opay_bank_m51a import require_statement
        require_statement(v,line,evidence,gross=n)
        if line.signed_kobo!=n-fee or parse_datetime(v['paid_at'])>line.occurred_at:raise ValueError('Exact verified allocated net credit required')
        if advance_rows(agreement).exclude(payload__provider_reference=reference).exists():raise ValueError('Mixed provider and independent credits require review')
        if not old:
            previous=advance_rows(agreement).last()
            if previous and receipt_context(previous).occurred_at>line.occurred_at:raise ValueError('Provider credit predates previous allocation')
    elif intent(cid) or provider_gross is not None:raise ValueError('Reserved checkout must be reconciled through provider route')
    if old:
        if old.payload.get('batch') is not None:raise ValueError('Replay the original grouped settlement')
        if (old.payload['evidence'],old.payload.get('provider_reference',''),old.payload['amount_kobo'],old.payload.get('provider_fee',0))!=(evidence,reference,n,fee):raise ValueError('Advance retry conflicts')
        return old
    if (provider and c.payload['state'] not in ('approved','paused','closed')) or (not provider and (c.payload['state']!='approved' or parse_datetime(c.payload['ends_at'])<=timezone.now())) or current['returned'] or (not current['count'] and agreement.settlements.exists()) or n<=0 or current['received']+n>agreement.amount_kobo or line.occurred_at<agreement.signed_at:raise ValueError('Agreement not accepting advance')
    check(actor,line.bank_reference,line.occurred_at,evidence)
    from .campaign_finance_r65 import evidence as unique_evidence
    unique_evidence(evidence)
    if not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Statement already matched')
    j=post_journal(reference=key,occurred_at=line.occurred_at,description='Reviewed M15 campaign advance',lines=advance_lines(n,fee))
    m=BankMovement055m.objects.create(statement=line,journal=j,kind='commercial_advance_r66',evidence_sha256=evidence,reviewed_by=actor)
    row=record_event(key=key,kind=ADVANCE,payload={'agreement':agreement.pk,'campaign':c.payload['identity'],'statement':line.pk,'movement':m.pk,'amount_kobo':n,'evidence':evidence,'actor':str(actor.pk),'provider_fee':fee,'provider_reference':reference,**({'provider_prior':prior} if provider else {})})
    state(agreement);return row


@transaction.atomic
def return_advance(actor,advance_id,statement_id,evidence,attested,*,opay_case_id=None):
    gate(actor);lock();e=DomainEvent.objects.get(pk=advance_id,kind=ADVANCE);p=e.payload
    agreement=CommercialAgreementM15.objects.select_for_update().get(pk=p['agreement']);c=bound(agreement.pk)
    if not c or c.payload['state']!='closed' or attested is not True:raise ValueError('Close campaign before returning advance')
    state(agreement);line=BankStatementLine.objects.select_for_update().get(pk=statement_id);key=f'r67-advance-return:{e.pk}:{line.pk}'
    from .opay_commercial_reversal_m51a import require_m15_debit
    require_m15_debit(e,line,evidence,opay_case_id)
    old=DomainEvent.objects.filter(kind=RETURN,payload__advance=e.pk,payload__statement=line.pk).first()
    if old:
        if old.payload.get('case') is not None:raise ValueError('Replay original grouped provider case')
        if old.payload['evidence']!=evidence:raise ValueError('Advance return retry conflicts')
        return old
    from .campaign_settlement_rules_r67 import return_amount
    returns=list(DomainEvent.objects.filter(kind=RETURN,payload__advance=e.pk).order_by('pk'))
    prior=sum(r.payload['amount_kobo'] for r in returns)
    n=return_amount(p['amount_kobo'],prior,line.signed_kobo)
    from .zero_m15_r79 import return_time
    last=return_time(returns[-1],agreement) if returns else receipt_context(e).occurred_at
    if earned_for(agreement,e) or line.occurred_at<last:raise ValueError('Unearned advance return chronology required')
    check(actor,line.bank_reference,line.occurred_at,evidence)
    from .campaign_finance_r65 import evidence as unique_evidence
    unique_evidence(evidence)
    if not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Statement already matched')
    j=post_journal(reference=key,occurred_at=line.occurred_at,description='Reviewed unearned M15 advance return',lines=[('deferred_revenue',n,0),('bank',0,n)])
    m=BankMovement055m.objects.create(statement=line,journal=j,kind='commercial_advance_return_r66',evidence_sha256=evidence,reviewed_by=actor)
    row=record_event(key=key,kind=RETURN,payload={'agreement':agreement.pk,'advance':e.pk,'statement':line.pk,'movement':m.pk,'amount_kobo':n,'evidence':evidence,'actor':str(actor.pk)})
    state(agreement);return row


def recognition(agreement,line,amount,evidence,*,zero_advance=None):
    """Called under M15's transaction lock before any settlement is written."""
    e=zero_advance if zero_advance is not None else advance_rows(agreement).filter(payload__statement=line.pk).first()
    if not e:
        if advance_rows(agreement).exists():raise ValueError('Advance agreement requires existing matched credit')
        return None
    c=bound(agreement.pk);current=state(agreement)
    from .campaign_checkout_r66 import provider_hold
    if c and c.payload['terms']['kind']=='challenge':
        from .ambassador_prize_r68 import summary as reserve_summary
        reserve=reserve_summary(c.payload['identity'])
        if not reserve or reserve['funded']!=reserve['cap']:raise ValueError('Signed prize schedule and collected reserve required')
    if not c or provider_hold(c.payload['identity']) or c.payload['state']!='closed' or parse_datetime(c.payload['ends_at'])>timezone.now() or current['received']!=agreement.amount_kobo or e.payload['evidence']!=evidence or earned_for(agreement,e) or DomainEvent.objects.filter(kind=EARN,payload__advance=e.pk).exists():raise ValueError('Fully funded original receipt, completed campaign and unrecognized advance required')
    from .advance_residual_r102 import recognition_amount
    recognition_amount(e.payload['amount_kobo'],DomainEvent.objects.filter(kind=RETURN,payload__advance=e.pk).values_list('payload__amount_kobo',flat=True),e.payload.get('provider_fee',0),amount)
    return e


def settlement_processing_fee(settlement):
    """For downstream reward-release and cost-recovery consumers. No fee from unverified records."""
    if settlement.zero_advance_id:
        state(settlement.agreement)
        return settlement.zero_advance.payload['provider_fee']
    if settlement.movement.kind not in ('commercial_advance_r66','campaign_batch_r67'):return 0
    state(settlement.agreement)
    e=advance_rows(settlement.agreement).get(payload__movement=settlement.movement_id)
    return e.payload.get('provider_fee',0)
