"""Direct (non-ambassador) campaign invoices and bank-backed lifecycle.
The existing M15 agreement path remains authoritative for ambassador contracts.
No bank transfer or provider charge is initiated by these services.
"""
from django.db import transaction
from django.db.models import Q
from uuid import UUID
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, BankStatementLine, BankMovement055m, FinanceAttachment, JournalEntry
from cwic.accounting055m import unmatched
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from cwic.services import record_event,post_journal
from .commercial_collection_m15 import gate,lock
from .models import StudentUser,CommercialAgreementM15,CommercialSettlementM15
from .campaign_rules_r64 import text
from .business_rules_m09 import integer
from .campaign_finance_rules_r65 import project,balances
from . import campaigns_r64 as campaign

PREFIX='campaign-r65:'
CONTRACT='finance.campaign_contract_r65'
POSTING='finance.campaign_posting_r65'
AWARD='finance.campaign_award_r65'


def contract(identity):
    return DomainEvent.objects.filter(key=PREFIX+'invoice:'+identity,kind=CONTRACT).first()


def evidence(digest):
    FinanceAttachment.objects.select_for_update().get(sha256=digest)
    source_evidence(digest)
    if (DomainEvent.objects.filter(kind='finance.campaign_batch_r67',payload__opay_report__digest=digest).exists() or DomainEvent.objects.filter(kind__in=('finance.opay_commercial_final_case_m51a','finance.opay_sponsor_final_case_m51a','finance.opay_reviewed_reversal_m51a'),payload__report_evidence=digest).exists() or DomainEvent.objects.filter(kind__in=('finance.opay_reviewed_single_credit_m51a','finance.opay_sponsor_credit_m51a','finance.opay_subscription_bank_credit_m51a'),payload__report_evidence=digest).exists() or BankMovement055m.objects.filter(evidence_sha256=digest).exists() or
        CommercialAgreementM15.objects.filter(contract_sha256=digest).exists() or
        CommercialSettlementM15.objects.filter(delivery_sha256=digest).exists() or
        DomainEvent.objects.filter(kind__in=(CONTRACT,POSTING,AWARD,'finance.commercial_advance_r66','finance.commercial_advance_return_r66','finance.campaign_noncash_award_r66','finance.campaign_noncash_fulfilled_r66','finance.m15_prize_schedule_r68','finance.m15_prize_award_r68','finance.m15_prize_post_r68'),payload__evidence=digest).exists() or
        DomainEvent.objects.filter(kind__in=('finance.m15_provider_reversal_r68','finance.netted_subscription_r73','finance.campaign_batch_r67'),payload__evidence=digest).exists() or
        DomainEvent.objects.filter(kind__in=('finance.commercial_dispute_clearance_r68',POSTING)).filter(Q(payload__decision_evidence=digest)|Q(payload__bank_evidence=digest)).exists()):
        raise ValueError('Independent unallocated evidence required')


@transaction.atomic
def issue(actor,identity,expected,signed_at,digest,prize_kobo,attested):
    gate(actor);lock();c=campaign.latest('campaign',identity);campaign.require_revision(c,expected)
    if not c or c.payload['state']!='submitted' or c.payload.get('agreement') or contract(identity):raise ValueError('Unbound submitted proposal required')
    p=c.payload
    from .university_ad_pricing_m27a import require_sellable
    require_sellable(p)
    business=campaign.latest('partner',p['partner'])
    if not business or business.payload['state']!='approved' or attested is not True:raise ValueError('Verified business and signed contract review required')
    if p['terms']['kind']=='employer':
        from .employer_publication_r74 import require_campaign
        require_campaign(p)
    check(actor,'Direct campaign contract',signed_at,digest)
    if signed_at<c.created_at or signed_at>=parse_datetime(p['ends_at']):raise ValueError('Contract date outside proposal period')
    evidence(digest);total=p['terms']['amount_kobo'];integer(prize_kobo,0,total-1)
    if p['terms']['kind']!='challenge' and prize_kobo:raise ValueError('Only a challenge can reserve cash prize funding')
    return record_event(key=PREFIX+'invoice:'+identity,kind=CONTRACT,payload={'campaign':identity,'partner':p['partner'],'proposal_revision':c.pk,'total_kobo':total,'prize_kobo':prize_kobo,'evidence':digest,'signed_at':signed_at.isoformat(),'actor':str(actor.pk),**({'university_ad_quote':p['university_ad_quote']} if p.get('university_ad_quote') else {})})


def reconcile(invoice):
    """Reconstruct against immutable bank movements, journal lines and evidence."""
    p=invoice.payload;identity=p['campaign'];source_evidence(p['evidence'])
    rows=list(DomainEvent.objects.filter(kind=POSTING,payload__campaign=identity).order_by('pk')[:1001])
    if len(rows)>1000:raise ValueError('Invoice exceeds supported reconciliation bound')
    ops=[];seen=set();paid_winners=set();last=parse_datetime(p['signed_at'])
    journals=JournalEntry.objects.prefetch_related('lines').in_bulk({row.payload['journal'] for row in rows})
    if len(journals)!=len(rows):raise ValueError('Missing or reused campaign journal')
    movements=BankMovement055m.objects.select_related('statement').in_bulk({row.payload['movement'] for row in rows if row.payload['movement'] is not None})
    nonbank_journal_ids={row.payload['journal'] for row in rows if row.payload['operation'] in ('recognize','recognize_period','tax_assess','provider_allocate','provider_refund_allocate')}
    if BankMovement055m.objects.filter(journal_id__in=nonbank_journal_ids).exists():raise ValueError('Recognition cannot consume a bank movement')
    award_rows={a.payload['winner']:a for a in awards(invoice)}
    used_movements=set();period_cutoff=None;recovery_since_period=False
    for row in rows:
        x=row.payload
        if x['invoice']!=invoice.pk or x['evidence'] in seen or x['evidence']==p['evidence']:raise ValueError('Conflicting posting identity')
        seen.add(x['evidence']);source_evidence(x['evidence'])
        j=journals[x['journal']];date=parse_datetime(x['occurred_at']);n=x['amount_kobo'];op=x['operation']
        if j.reference!=row.key or j.occurred_at!=date or date<last:raise ValueError('Posting chronology or journal mismatch')
        last=date
        if op=='recognize_period':
            from .campaign_accounting_m27a import period_delta,reviewed_period
            if p['prize_kobo']:raise ValueError('Period recognition cannot allocate prize funds')
            pub=DomainEvent.objects.get(pk=x['publication_revision'],kind=campaign.PREFIX+'campaign')
            cutoff=parse_datetime(x['cutoff'])
            if pub.payload.get('state') not in ('approved','closed') or pub.payload.get('identity')!=identity or pub.payload.get('partner')!=p['partner'] or pub.payload.get('terms',{}).get('amount_kobo')!=p['total_kobo'] or pub.created_at>date or cutoff>date or (period_cutoff and cutoff<period_cutoff):raise ValueError('Reviewed period evidence conflict')
            start,end=reviewed_period(pub.payload,cutoff)
            before=balances(p['total_kobo'],p['prize_kobo'],ops)
            base_key=PREFIX+identity+':period:'+str(int(cutoff.timestamp()))
            expected_key=base_key
            if period_cutoff==cutoff:
                if not recovery_since_period:raise ValueError('Same cutoff needs a subsequent verified chargeback recovery')
                expected_key=base_key+':recovery:'+x['evidence']
            if n!=period_delta(p['total_kobo'],before,start,end,cutoff) or row.key!=expected_key:raise ValueError('Reviewed period amount conflict')
            period_cutoff=cutoff;recovery_since_period=False
        ops.append((op,n,x['bucket']))
        if op in ('recognize','recognize_period','tax_assess','provider_allocate','provider_refund_allocate'):
            if x['movement'] is not None:raise ValueError('Recognition cannot consume a bank movement')
        else:
            m=movements.get(x['movement'])
            if m is None or m.pk in used_movements:raise ValueError('Missing or reused campaign bank movement')
            used_movements.add(m.pk)
            if m.journal_id!=j.pk or m.kind!='campaign_'+op+'_r65' or m.evidence_sha256!=x['evidence'] or m.statement.occurred_at!=date or m.statement.signed_kobo!=(n-x['bucket'] if op=='provider_receive' else n if op in ('receive','tax_recover','cost_recover','chargeback_restore') else -n):raise ValueError('Bank movement mismatch')
        if op=='chargeback_restore':
            from .campaign_chargeback_restore_m27a import validate
            validate(invoice,row,rows[:len(ops)-1]);recovery_since_period=True
        if op in ('provider_refund','provider_refund_allocate'):
            from .campaign_reversals_r67 import validate_posting
            validate_posting(invoice,row)
            if op=='provider_refund_allocate':
                from .campaign_settlement_r67 import BATCH,validate_batch
                batch=DomainEvent.objects.get(pk=x['batch'],kind=BATCH);validate_batch(batch)
                if not any(a['case']==x['provider_case'] and a['campaign']==identity for a in batch.payload.get('reversals',[])):raise ValueError('Missing settlement reversal allocation')
        if op=='provider_allocate':
            from .campaign_settlement_r67 import BATCH,validate_batch
            batch=DomainEvent.objects.get(pk=x['batch'],kind=BATCH);validate_batch(batch)
            a=next((a for a in batch.payload['allocations'] if a['campaign']==identity),None)
            if not a or a['prior']!=sum(v for kind,v,_ in ops[:-1] if kind=='provider_allocate') or any(kind in ('receive','provider_receive') for kind,_,_ in ops[:-1]):raise ValueError('Provider allocation sequence conflict')
        if op=='provider_receive':
            from .campaign_checkout_r66 import settlement_data
            provider=settlement_data(invoice,allow_opay=True)
            from .opay_bank_m51a import require_statement
            require_statement(provider,m.statement,x['evidence'],gross=n)
            if any(kind=='provider_allocate' for kind,_,_ in ops[:-1]) or provider['gross_kobo']!=n or provider['fee_kobo']!=x['bucket'] or parse_datetime(provider['paid_at'])>date:raise ValueError('Provider settlement mismatch')
        if op=='prize':
            if not x.get('winner') or x['winner'] in paid_winners:raise ValueError('Duplicate historical winner settlement')
            paid_winners.add(x['winner'])
            a=award_rows.get(x['winner'])
            if not a or a.payload['amount_kobo']!=n or a.created_at>row.created_at or a.created_at>date:raise ValueError('Award evidence mismatch')
            source_evidence(a.payload['evidence'])
    expected=list(project(p['total_kobo'],p['prize_kobo'],ops))
    for row,(_,lines) in zip(rows,expected):
        j=journals[row.payload['journal']]
        if sorted((line.account,line.debit_kobo,line.credit_kobo) for line in j.lines.all())!=sorted(lines):raise ValueError('Posting lines do not reconcile')
    actual=set(JournalEntry.objects.filter(reference__startswith=PREFIX+identity+':').values_list('reference',flat=True))
    if actual!={r.key for r in rows}:raise ValueError('Orphan campaign journal')
    return balances(p['total_kobo'],p['prize_kobo'],ops),ops,last


def awards(invoice):
    rows=list(DomainEvent.objects.filter(kind=AWARD,payload__campaign=invoice.payload['campaign']).order_by('pk'))
    seen=set();evidence_seen=set()
    for row in rows:
        p=row.payload;winner=p['winner'];digest=p['evidence']
        source_evidence(digest)
        if p['invoice']!=invoice.pk or row.key!=PREFIX+'award:'+invoice.payload['campaign']+':'+winner or winner in seen or digest in evidence_seen or digest==invoice.payload['evidence']:
            raise ValueError('Award invoice, identity or independent evidence mismatch')
        integer(p['amount_kobo'],1);seen.add(winner);evidence_seen.add(digest)
    return rows


@transaction.atomic
def approve_award(actor,identity,winner_id,amount,digest,attested):
    gate(actor);lock();winner_id=str(UUID(str(winner_id)));invoice=contract(identity);c=campaign.latest('campaign',identity)
    if not invoice or not c or c.payload['terms']['kind']!='challenge' or c.payload['state']!='closed' or parse_datetime(c.payload['ends_at'])>timezone.now() or attested is not True:raise ValueError('Ended challenge with reviewed results required')
    if not StudentUser.objects.filter(pk=winner_id,is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists():raise ValueError('Verified winner required')
    from .campaign_checkout_r66 import provider_hold
    if provider_hold(identity):raise ValueError('Provider reversal case requires reconciliation')
    from .group_d_r70 import authorize_award
    authorize_award(identity,winner_id,cash=amount)
    integer(amount,1);current,_,_=reconcile(invoice)
    if current['collected']!=invoice.payload['total_kobo'] or current['fee_refund']:raise ValueError('Fully funded challenge required')
    prior=awards(invoice)
    if any(a.payload['winner']==str(winner_id) for a in prior):raise ValueError('Winner already approved')
    if sum(a.payload['amount_kobo'] for a in prior)+amount+current['prize_refund']>invoice.payload['prize_kobo']:raise ValueError('Award exceeds prize reserve')
    check(actor,'Challenge result and winner review',timezone.now(),digest);evidence(digest)
    return record_event(key=PREFIX+'award:'+identity+':'+str(winner_id),kind=AWARD,payload={'campaign':identity,'invoice':invoice.pk,'winner':str(winner_id),'amount_kobo':amount,'evidence':digest,'actor':str(actor.pk)})


@transaction.atomic
def post(actor,identity,operation,digest,*,statement_id=None,bucket='',attested=False,winner_id=None,reason='',amount_kobo=None,provider_case_id=None,cutoff=None):
    gate(actor);lock();invoice=contract(identity);c=campaign.latest('campaign',identity)
    if not invoice or not c or c.payload.get('agreement'):raise ValueError('Direct invoice required')
    if operation not in ('receive','recognize','recognize_period','prize','refund','provider_receive','tax_assess','tax_pay','direct_cost','tax_recover','cost_recover','provider_refund') or attested is not True:raise ValueError('Explicit independent review required')
    if operation=='refund':
        from .campaign_checkout_r66 import intent
        i=intent(identity)
        if i and i.payload.get('provider')=='opay':raise ValueError('OPay refund requires final reviewed provider case')
    if operation=='provider_refund':
        from .campaign_reversals_r67 import case_for_post
        provider_case=case_for_post(invoice,provider_case_id,allow_opay=True)
        integer(bucket,0,provider_case.snapshot['amount_kobo'])
    elif provider_case_id is not None:raise ValueError('Provider case only applies to provider reversal')
    if winner_id is not None:winner_id=str(UUID(str(winner_id)))
    reason=text(reason,240);p=invoice.payload;data=c.payload
    if operation!='recognize_period' and cutoff is not None:raise ValueError('Cutoff only for period recognition')
    if operation in ('recognize','recognize_period','tax_assess'):
        if statement_id or winner_id or bucket:raise ValueError('Nonbank posting has no bank debit or winner')
        if operation=='recognize_period':
            if cutoff is None or timezone.is_naive(cutoff) or cutoff.microsecond or cutoff>timezone.now():raise ValueError('Reviewed cutoff must be an elapsed whole second with timezone')
            key=PREFIX+identity+':period:'+str(int(cutoff.timestamp()))
            base=DomainEvent.objects.filter(key=key,kind=POSTING).first()
            if base and base.payload['evidence']!=digest:
                key+=':recovery:'+digest
        else:key=PREFIX+identity+(':recognize' if operation=='recognize' else ':tax:'+digest)
    else:
        integer(statement_id,1);key=PREFIX+identity+':bank:'+str(statement_id)
    if operation=='provider_receive':
        if bucket:raise ValueError('Provider fee is verified, not entered manually')
        from .campaign_checkout_r66 import settlement_data
        provider=settlement_data(invoice,allow_opay=True);bucket=provider['fee_kobo']
    elif operation=='receive':
        from .campaign_checkout_r66 import intent
        if intent(identity):raise ValueError('Existing checkout must be reconciled using verified provider settlement')
    if operation=='tax_assess':integer(amount_kobo,1)
    elif amount_kobo is not None:raise ValueError('Amount is derived from source evidence')
    old=DomainEvent.objects.filter(key=key,kind=POSTING).first()
    if old:
        if (old.payload['operation'],old.payload['evidence'],old.payload['bucket'],old.payload.get('winner'),old.payload['reason'])!=(operation,digest,bucket,str(winner_id) if winner_id else None,reason):raise ValueError('Conflicting retry')
        if operation=='provider_refund' and old.payload.get('provider_case')!=provider_case_id:raise ValueError('Provider case retry conflict')
        if operation=='tax_assess' and old.payload['amount_kobo']!=amount_kobo:raise ValueError('Assessment retry conflict')
        reconcile(invoice)
        from .business_acquisition_m26a import process_campaign_settlement_safely, reconcile_campaign_refund_safely
        process_campaign_settlement_safely(identity)
        reconcile_campaign_refund_safely(identity)
        return old
    from .campaign_checkout_r66 import provider_hold
    if operation in ('recognize','recognize_period','prize') and provider_hold(identity):raise ValueError('Provider reversal case requires reconciliation')
    current,ops,last=reconcile(invoice);evidence(digest)
    now=timezone.now();line=None;period_fields={}
    if operation=='recognize_period':
        from .campaign_accounting_m27a import period_delta,reviewed_period
        if data['state'] not in ('approved','closed') or p['prize_kobo']:raise ValueError('Reviewed direct listing service required')
        start,end=reviewed_period(data,cutoff)
        # Owner evidence certifies service delivery through cutoff; time alone is not proof.
        n=period_delta(p['total_kobo'],current,start,end,cutoff);date=now
        check(actor,'Reviewed campaign service through cutoff',date,digest)
        period_fields={'cutoff':cutoff.isoformat(),'publication_revision':c.pk}
    elif operation=='recognize':
        if data['state']!='closed' or parse_datetime(data['ends_at'])>now or (data.get('listing_rate_revision') is not None and not data.get('published_at')):raise ValueError('Close completed published campaign before recognizing delivered fee')
        from .campaign_finance_rules_r65 import remaining_fee
        date=now;n=remaining_fee(p['total_kobo'],p['prize_kobo'],current)
        check(actor,'Campaign delivery review',date,digest)
    elif operation=='tax_assess':
        if data['state'] not in ('approved','paused','closed'):raise ValueError('Approved contract required for tax assessment')
        date=now;n=amount_kobo;check(actor,'Campaign tax assessment',date,digest)
    else:
        line=BankStatementLine.objects.select_for_update().get(pk=statement_id);date=line.occurred_at
        check(actor,line.bank_reference,date,digest)
        if not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Statement already matched')
        n=line.signed_kobo if operation in ('receive','tax_recover','cost_recover') else -line.signed_kobo
        if operation=='provider_receive':
            n=provider['gross_kobo']
            from .opay_bank_m51a import require_statement
            require_statement(provider,line,digest,gross=n)
            if line.signed_kobo!=n-bucket or date<parse_datetime(provider['paid_at']):raise ValueError('Exact provider net bank credit required')
            # A late charge on a closed/rejected invoice still needs accounting and refund.
            if data['state'] not in ('approved','paused','closed','rejected'):raise ValueError('Approved provider invoice required')
        if operation=='receive' and data['state'] not in ('submitted','approved'):raise ValueError('Campaign not accepting payment')
        if operation in ('tax_pay','direct_cost','tax_recover','cost_recover') and data['state'] not in ('approved','paused','closed'):raise ValueError('Reviewed campaign required for costs')
        if operation=='tax_pay':
            from cwic.models import FinanceClose,JournalLine
            from cwic.accounting055m import ledger_balance
            FinanceClose.objects.get_or_create(pk=1);FinanceClose.objects.select_for_update().get(pk=1)
            if JournalLine.objects.filter(account='tax_payable',entry__occurred_at__gt=date).exists() or n>max(0,-ledger_balance(date,'tax_payable')):raise ValueError('Tax payment exceeds chronological assessed liability')
        if operation in ('refund','provider_refund') and data['state'] not in ('rejected','closed'):raise ValueError('Close or reject campaign before refunding')
        if operation=='prize':
            if data['terms']['kind']!='challenge' or data['state']!='closed' or date<parse_datetime(data['ends_at']):raise ValueError('Ended challenge and reviewed winner required')
            # Owner attests independent verified competition results and matching beneficiary transfer evidence.
            # Group D will supply authoritative challenge-result records; this is reviewed settlement only.
            if not winner_id or not StudentUser.objects.filter(pk=winner_id,is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists():raise ValueError('Verified winner account required')
            award=DomainEvent.objects.filter(kind=AWARD,key=PREFIX+'award:'+identity+':'+str(winner_id)).first()
            if not award or award.payload['invoice']!=invoice.pk or award.payload['amount_kobo']!=n or award.created_at>date:raise ValueError('Exact independently approved award required before bank debit')
            from .group_d_r70 import authorize_award
            authorize_award(identity,winner_id,cash=n)
            source_evidence(award.payload['evidence'])
            if DomainEvent.objects.filter(kind=POSTING,payload__campaign=identity,payload__operation='prize',payload__winner=str(winner_id)).exists():raise ValueError('Winner already settled for this campaign')
        if operation=='provider_refund':
            if provider_case.snapshot.get('provider')=='opay':
                from .opay_commercial_reversal_m51a import require_debit
                require_debit(invoice,provider_case,line,digest)
            if n!=provider_case.snapshot['amount_kobo'] or date<parse_datetime(provider_case.snapshot['occurred_at']):raise ValueError('Exact final provider reversal bank debit required')
            if DomainEvent.objects.filter(kind=POSTING,payload__campaign=identity,payload__operation='refund').exists():raise ValueError('Unlinked historical refunds require manual reconciliation')
            if provider_case.status=='recorded' or DomainEvent.objects.filter(kind=POSTING,payload__provider_case=provider_case_id).exists():raise ValueError('Provider reversal already allocated')
            from .group_d_r70 import committed_cash
            if max(committed_cash(identity),sum(a.payload['amount_kobo'] for a in awards(invoice)))+current['prize_refund']+n-bucket>p['prize_kobo']:raise ValueError('Provider reversal would consume committed prizes')
        if operation=='refund' and bucket=='prize':
            from .group_d_r70 import committed_cash,require_prize_return_ready
            require_prize_return_ready(identity)
            reserved=max(committed_cash(identity),sum(a.payload['amount_kobo'] for a in awards(invoice)))
            if reserved+current['prize_refund']+n>p['prize_kobo']:raise ValueError('Cannot refund approved awards')
    if date<last or (operation!='prize' and winner_id) or (operation not in ('refund','provider_receive','provider_refund') and bucket):raise ValueError('Invalid posting chronology or allocation')
    _,lines=list(project(p['total_kobo'],p['prize_kobo'],ops+[(operation,n,bucket)]))[-1]
    journal=post_journal(reference=key,occurred_at=date,description='Reviewed direct campaign '+operation,lines=lines)
    movement=BankMovement055m.objects.create(statement=line,journal=journal,kind='campaign_'+operation+'_r65',evidence_sha256=digest,reviewed_by=actor) if line else None
    row=record_event(key=key,kind=POSTING,payload={'campaign':identity,'invoice':invoice.pk,'operation':operation,'amount_kobo':n,'bucket':bucket,'evidence':digest,'journal':journal.pk,'movement':movement.pk if movement else None,'winner':str(winner_id) if winner_id else None,'occurred_at':date.isoformat(),'reason':reason,'actor':str(actor.pk),**period_fields,**({'provider_case':provider_case_id} if operation=='provider_refund' else {})})
    if operation=='provider_refund':
        provider_case.status='recorded';provider_case.save(update_fields=['status','updated_at'])
    reconcile(invoice)
    from .business_acquisition_m26a import process_campaign_settlement_safely, reconcile_campaign_refund_safely
    process_campaign_settlement_safely(identity)
    reconcile_campaign_refund_safely(identity)
    return row


def summary(identity):
    row=contract(identity)
    if not row:return None
    s,_,_=reconcile(row);return {'invoice':row.pk,'total_kobo':row.payload['total_kobo'],'prize_kobo':row.payload['prize_kobo'],'awarded_kobo':sum(a.payload['amount_kobo'] for a in awards(row)),**s}
