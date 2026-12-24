"""M27A reconciliation adapters over existing campaign and reward ledgers.
No payment, journal or reward is created by these read-only projections.
"""
def commission_totals(gross, earned, reversed_kobo, restored, restored_reversed, allocated, receivable):
    vals=(gross,earned,reversed_kobo,restored,restored_reversed,allocated,receivable)
    if any(type(x) is not int or x<0 for x in vals):raise ValueError('Invalid verified commission amount')
    if earned>gross or reversed_kobo>earned or restored_reversed>restored or restored-restored_reversed>reversed_kobo:
        raise ValueError('Commission/recovery exceeds original accrual')
    net=earned-reversed_kobo+restored-restored_reversed
    return {'commission_gross_kobo':earned,'commission_net_kobo':net,'commission_reversed_kobo':earned-net,
            'commission_allocated_kobo':allocated,'commission_receivable_kobo':receivable,
            'commission_unallocated_kobo':max(0,net-allocated), 'commission_review_required':allocated>net}


def receipt_partition(total, positive, offset, verified=None):
    if any(type(n) is not int or n<0 for n in (total,positive,offset)) or positive+offset!=total:
        raise ValueError('Receipt evidence does not reconcile')
    if verified is not None and (type(verified) is not int or verified<total):
        raise ValueError('Provider receipt does not reconcile')
    return {'positive_bank_backed_gross_kobo':positive,'nonpositive_or_netted_gross_kobo':offset,
            'provider_verified_pending_kobo':0 if verified is None else verified-total}


def receipt_projection(identity, received, agreement=None):
    from cwic.models import BankMovement055m, DomainEvent
    from .campaign_checkout_r66 import billing, verified, settlement_data
    from .campaign_finance_r65 import POSTING
    from .commercial_advance_r66 import advance_rows
    positive=offset=0
    def add(amount, movement_id):
        nonlocal positive,offset
        if type(amount) is not int or amount<=0:raise ValueError('Invalid collection amount')
        if movement_id is None:offset+=amount;return
        m=BankMovement055m.objects.select_related('statement').get(pk=movement_id)
        if m.statement.signed_kobo>0:positive+=amount
        else:offset+=amount
    if agreement is not None:
        rows=advance_rows(agreement)
        if rows.exists():
            for e in rows: add(e.payload['amount_kobo'],e.payload.get('movement'))
        else:
            for s in agreement.settlements.all():add(s.amount_kobo,s.movement_id)
    else:
        from .campaign_settlement_r67 import BATCH
        for e in DomainEvent.objects.filter(kind=POSTING,payload__campaign=identity,payload__operation__in=('receive','provider_receive','provider_allocate')).order_by('pk'):
            x=e.payload
            if x['operation']=='provider_allocate':
                batch=DomainEvent.objects.get(pk=x['batch'],kind=BATCH)
                add(x['amount_kobo'],batch.payload.get('movement'))
            else:add(x['amount_kobo'],x['movement'])
    amount=None
    if verified(identity):
        _,invoice=billing(identity)
        amount=settlement_data(invoice)['gross_kobo']
    return receipt_partition(received,positive,offset,amount)


def direct_projection(state, commission):
    """Recorded gross/net financial amounts, not projected profit or pending provider cash."""
    if any(type(state[k]) is not int or state[k]<0 for k in ('collected','returned','recognized','earned_refund','deferred','provider_fees','tax_assessed','tax_recovered','direct_cost','cost_recovered')):
        raise ValueError('Invalid reconciled campaign state')
    if state['returned']>state['collected'] or state['earned_refund']>state['recognized']:
        raise ValueError('Invalid reconciled refund')
    result={'gross_settled_kobo':state['collected'],'refund_kobo':state['returned'],
            'gross_refund_kobo':state.get('gross_returned',state['returned']),'chargeback_recovered_kobo':state.get('chargeback_recovered',0),
            'recognized_revenue_kobo':state['recognized']-state['earned_refund'],'deferred_kobo':state['deferred'],
            'fees_kobo':state['provider_fees'],'net_tax_kobo':state['tax_assessed']-state['tax_recovered'],
            'net_direct_cost_kobo':state['direct_cost']-state['cost_recovered'],**commission}
    result['pending_contract_kobo']=max(0,state.get('total_kobo',state['collected'])-state['collected'])
    result['net_retained_kobo']=result['recognized_revenue_kobo']-result['fees_kobo']-result['net_tax_kobo']-result['net_direct_cost_kobo']-commission['commission_net_kobo']
    return result


def _validate_claim_entry(entry, claim, *, original):
    from .financial_core_m14 import _payable_account, _journal_reference
    if (entry.beneficiary_id!=claim.acquisition.appointment.user_id or entry.appointment_id!=claim.acquisition.appointment_id
            or entry.university_id!=claim.acquisition.appointment.university_id or entry.category!='commercial_commission'
            or entry.source_id!=claim.pk or not entry.journal_entry_id
            or entry.source_type!=('m26a_campaign_commission' if original else 'm26a_campaign_commission_recovery')):
        raise ValueError('Campaign commission identity or journal conflict')
    if original and (entry.pk!=claim.ledger_entry_id or entry.amount_kobo!=claim.commission_kobo or entry.source_key!=f'm26a-campaign-commission:{claim.pk}'):
        raise ValueError('Original campaign accrual identity conflict')
    if not original and (not entry.source_key.startswith(f'm26a-campaign-recovery:{claim.pk}:') or entry.policy_id!=claim.ledger_entry.policy_id):
        raise ValueError('Campaign recovery identity conflict')
    j=entry.journal_entry
    if j.reference!=_journal_reference('m14-accrual:',entry.source_key) or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted([('commission_expense',entry.amount_kobo,0),(_payable_account(entry.category,entry.appointment_id),0,entry.amount_kobo)]):
        raise ValueError('Campaign commission journal mismatch')
    for rev in entry.reversals.select_related('journal_entry').all():
        if not rev.journal_entry_id or not 0<=rev.receivable_kobo<=rev.amount_kobo:
            raise ValueError('Campaign reversal journal missing')
        lines=[('commission_expense',0,rev.amount_kobo)]
        if rev.receivable_kobo:lines.append(('ambassador_receivable',rev.receivable_kobo,0))
        if rev.amount_kobo>rev.receivable_kobo:lines.append((_payable_account(entry.category,entry.appointment_id),rev.amount_kobo-rev.receivable_kobo,0))
        if rev.journal_entry.reference!=_journal_reference('m14-reversal:',rev.source_key) or sorted(rev.journal_entry.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(lines):
            raise ValueError('Campaign reversal journal mismatch')


def verified_claim_projection(identity, *, state=None):
    from .models import BusinessCampaignCommissionClaimM26A, RewardLedgerEntryM14
    from .financial_core_m14 import _allocated, ledger_receivable_outstanding
    from .campaign_finance_r65 import summary
    if state is None:state=summary(identity)
    if state is None:raise ValueError('Direct reconciled campaign required')
    claim=BusinessCampaignCommissionClaimM26A.objects.select_related('ledger_entry','acquisition__appointment').filter(campaign_identity=identity).first()
    receipts=receipt_projection(identity,state['collected'])
    if not claim:
        return direct_projection(state,commission_totals(state['collected'],0,0,0,0,0,0)|{'commission_recorded':False,'commission_reserved_kobo':0,'commission_paid_kobo':0,**receipts})
    if claim.gross_kobo!=state['total_kobo'] or state['collected']!=claim.gross_kobo:
        raise ValueError('Commission claim funding conflict')
    entry=claim.ledger_entry
    if claim.commission_kobo and (not entry or entry.amount_kobo!=claim.commission_kobo or entry.source_id!=claim.pk or entry.source_type!='m26a_campaign_commission' or entry.beneficiary_id!=claim.acquisition.appointment.user_id or entry.category!='commercial_commission' or not entry.journal_entry_id):
        raise ValueError('Commission accrual missing or inconsistent')
    if not claim.commission_kobo and entry:raise ValueError('Zero commission must not have ledger accrual')
    recovery=list(RewardLedgerEntryM14.objects.filter(source_type='m26a_campaign_commission_recovery',source_id=claim.pk).prefetch_related('reversals').order_by('pk')[:101])
    if len(recovery)>100 or any(e.beneficiary_id!=claim.acquisition.appointment.user_id or e.category!='commercial_commission' or not e.journal_entry_id for e in recovery):raise ValueError('Commission recovery review required')
    entries=([entry] if entry else [])+recovery
    if entry:_validate_claim_entry(entry,claim,original=True)
    for restored_entry in recovery:_validate_claim_entry(restored_entry,claim,original=False)
    reversed_kobo=sum(r.amount_kobo for r in entry.reversals.all()) if entry else 0
    totals=commission_totals(claim.gross_kobo,claim.commission_kobo,reversed_kobo,sum(e.amount_kobo for e in recovery),sum(r.amount_kobo for e in recovery for r in e.reversals.all()),sum(_allocated(e) for e in entries),sum(ledger_receivable_outstanding(e) for e in entries))
    expected=claim.commission_kobo*state['returned']//claim.gross_kobo
    totals['commission_review_required'] |= totals['commission_reversed_kobo']!=expected or totals['commission_receivable_kobo']>0
    totals['commission_recorded']=True
    totals['commission_reserved_kobo']=sum(_allocated(e,('requested','approved')) for e in entries)
    totals['commission_paid_kobo']=sum(_allocated(e,('paid',)) for e in entries)
    return direct_projection(state,totals|receipts)


def require_campaign_withdrawal(entry):
    """An M26A claim ID is NOT an M15 settlement ID. Fail closed on offsets or stale reversals."""
    from .models import BusinessCampaignCommissionClaimM26A
    from .campaign_checkout_r66 import provider_hold
    from .campaign_finance_r65 import POSTING, contract
    from cwic.models import DomainEvent, BankMovement055m
    claim=BusinessCampaignCommissionClaimM26A.objects.select_related('acquisition__appointment').get(pk=entry.source_id)
    if entry.beneficiary_id!=claim.acquisition.appointment.user_id or entry.category!='commercial_commission' or not entry.journal_entry_id:
        raise ValueError('Campaign commission beneficiary/source conflict')
    if entry.source_type=='m26a_campaign_commission' and claim.ledger_entry_id!=entry.pk:raise ValueError('Campaign ledger binding conflict')
    _validate_claim_entry(entry,claim,original=entry.source_type=='m26a_campaign_commission')
    projection=verified_claim_projection(claim.campaign_identity)
    if (projection['commission_review_required'] or projection['positive_bank_backed_gross_kobo']!=projection['gross_settled_kobo'] or provider_hold(claim.campaign_identity)):raise ValueError('Campaign reversal/commission reconciliation requires review')
    invoice=contract(claim.campaign_identity)
    if not invoice:raise ValueError('Missing campaign invoice')
    postings=list(DomainEvent.objects.filter(kind=POSTING,payload__campaign=claim.campaign_identity,payload__operation__in=('receive','provider_receive','provider_allocate')).order_by('pk')[:1001])
    if not postings or len(postings)>1000:raise ValueError('Campaign bank settlement review required')
    # Direct and single-provider receipt postings bind exact bank movements in
    # reconcile(). Grouped provider allocations need their actual positive bank
    # batch proof; do not allow zero-net/non-bank offsets to release cash.
    if any(p.payload['operation']=='provider_allocate' for p in postings):
        from .campaign_settlement_r67 import BATCH,validate_batch
        for p in postings:
            batch=DomainEvent.objects.get(pk=p.payload['batch'],kind=BATCH);validate_batch(batch)
            movement=BankMovement055m.objects.filter(pk=batch.payload.get('movement')).select_related('statement').first()
            if movement is None or movement.statement.signed_kobo<=0:raise ValueError('Non-bank settlement does not establish cash eligibility')
    elif any(not p.payload.get('movement') for p in postings):raise ValueError('Bank movement required')
    return projection


def period_delta(total, state, start, end, cutoff):
    from cwic.finance_math051 import earned_amount
    if type(total) is not int or total<=0 or state['collected']!=total:
        raise ValueError('Full original funding required')
    if cutoff<=start or cutoff>end:raise ValueError('Reviewed cutoff outside published period')
    cap=total-state['fee_refund']+state['earned_refund']
    target=min(cap,earned_amount(total,start,end,cutoff))
    delta=target-state['recognized']
    if delta<=0:raise ValueError('No incremental reviewed revenue to recognize')
    return delta


def reviewed_period(data, cutoff):
    from .listing_rules_r163 import aware
    if data.get('listing_rate_revision') is None or not data.get('published_at') or data.get('terms',{}).get('kind') not in ('campus_business','event'):
        raise ValueError('Published listing required')
    start,end=aware(data['starts_at']),aware(data['ends_at'])
    if aware(data['published_at'])!=start:raise ValueError('Published service period conflicts')
    if not start<cutoff<=end:raise ValueError('Cutoff outside published period')
    return start,end


def agreement_period_review(recognition, completed_at):
    """M15 is a signed single-delivery contract, not an inferred daily schedule.
    Historical journal amounts remain authoritative; flag early recognition rather
    than retrospectively moving liabilities or fabricating deferred balances.
    """
    if completed_at is None:return bool(recognition)
    return any(row['recognized_at']<completed_at for row in recognition)


def agreement_projection(identity, agreement_id):
    """Read-only audited agreement projection; no new journal, settlement or payout."""
    from .models import CommercialAgreementM15, RewardLedgerEntryM14
    from .commercial_audit_r67 import agreement_state
    from .commercial_advance_r66 import advance_rows, state, bound
    from .financial_core_m14 import _allocated, ledger_receivable_outstanding
    agreement=CommercialAgreementM15.objects.get(pk=agreement_id)
    campaign=bound(agreement.pk)
    if not campaign or campaign.payload['identity']!=identity or campaign.payload['terms']['amount_kobo']!=agreement.amount_kobo:
        raise ValueError('Agreement campaign binding conflict')
    advances=advance_rows(agreement)
    if agreement.settlements.count()>1000 or advances.count()>1000:
        raise ValueError('Agreement history exceeds bounded owner reconciliation')
    audited=agreement_state(agreement)
    advanced=advances.exists()
    received=state(agreement) if advanced else {'received':audited['gross'],'returned':audited['refunded'],'deferred':0,'net_recognized':audited['gross']-audited['refunded']}
    settlements=list(agreement.settlements.all())
    entries=list(RewardLedgerEntryM14.objects.filter(source_type='commercial_settlement',source_id__in=[s.pk for s in settlements]))
    earned=sum(s.commission_kobo for s in settlements)
    reversed_amount=sum(r.commission_reversed_kobo for s in settlements for r in s.refunds.all())
    fees=sum(e.payload.get('provider_fee',0) for e in advances)
    # Settlement direct_cost includes the processing fee; subtract only fees already recognized.
    from cwic.models import DomainEvent
    from .commercial_advance_r66 import EARN
    earned_fees=sum(DomainEvent.objects.get(pk=e.payload['advance']).payload.get('provider_fee',0) for e in DomainEvent.objects.filter(kind=EARN,payload__agreement=agreement.pk)) if advanced else 0
    tax=sum(s.tax_kobo for s in settlements)
    costs=sum(s.direct_cost_kobo for s in settlements)-earned_fees
    tax_recovered=audited['tax_recovered'];cost_recovered=audited['cost_recovered']
    if not 0<=tax_recovered<=tax or not 0<=cost_recovered<=costs:raise ValueError('Agreement recovery exceeds original cost')
    if costs<0 or fees<earned_fees:raise ValueError('Agreement fee evidence conflict')
    commission=commission_totals(received['received'],earned,reversed_amount,0,0,sum(_allocated(e) for e in entries),sum(ledger_receivable_outstanding(e) for e in entries))
    result={'gross_settled_kobo':received['received'],'refund_kobo':received['returned'],'recognized_revenue_kobo':received['net_recognized'],'deferred_kobo':received['deferred'],'fees_kobo':fees,'gross_tax_kobo':tax,'tax_recovered_kobo':tax_recovered,'gross_direct_cost_kobo':costs,'cost_recovered_kobo':cost_recovered,'net_tax_kobo':tax-tax_recovered,'net_direct_cost_kobo':costs-cost_recovered,**commission,'commission_recorded':True}
    result['commission_reserved_kobo']=sum(_allocated(e,('requested','approved')) for e in entries)
    result['commission_paid_kobo']=sum(_allocated(e,('paid',)) for e in entries)
    result.update(receipt_projection(identity,received['received'],agreement=agreement))
    result['pending_contract_kobo']=max(0,agreement.amount_kobo-received['received'])
    result['net_retained_kobo']=result['recognized_revenue_kobo']-fees-result['net_tax_kobo']-result['net_direct_cost_kobo']-commission['commission_net_kobo']
    from .campaigns_r64 import PREFIX
    from .listing_rules_r163 import aware
    # Only a completed immutable campaign revision can support the service cutoff.
    closed=DomainEvent.objects.filter(kind=PREFIX+'campaign',payload__identity=identity,payload__agreement=agreement.pk,payload__state='closed').order_by('pk').first()
    completed_at=None
    if closed:
        candidate=aware(closed.payload['ends_at'])
        if closed.created_at>=candidate and closed.payload['terms']['amount_kobo']==agreement.amount_kobo:
            completed_at=candidate
    result['recognition_basis']='signed_single_delivery_journal'
    result['period_review_required']=agreement_period_review(audited['recognition'],completed_at)
    result['commission_review_required'] |= result['period_review_required'] or bool(received['returned'])
    return result
