"""Owner-reviewed fixed assets. Never re-post purchase or move cash."""
from datetime import timezone as utc_timezone
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from .models import FixedAsset056, AssetDepreciation056, AssetDisposal056, BankMovement055m, BankStatementLine, FinanceClose
from .finance053 import check
from .finance055k import source_evidence
from .finance_rules056 import depreciation_target, depreciation_lines, disposal_lines
from .services import post_journal, record_event

@transaction.atomic
def register(*,actor,movement_id,label,residual,life_days,available_at,evidence):
    check(actor,'asset registration',available_at,evidence);source_evidence(evidence)
    movement=BankMovement055m.objects.select_for_update().select_related('statement','journal').get(pk=movement_id)
    cost=-movement.statement.signed_kobo
    if movement.kind!='equipment_purchase' or available_at<movement.journal.occurred_at or sorted(movement.journal.lines.values_list('account','debit_kobo','credit_kobo'))!=[('bank',0,cost),('equipment_cost',cost,0)]:
        raise ValueError('Exact recorded equipment purchase required')
    if not isinstance(label,str) or not 1<=len(label.strip())<=160:raise ValueError('Asset label required')
    depreciation_target(cost,residual,life_days,available_at,available_at)
    values=dict(label=label.strip(),cost_kobo=cost,residual_kobo=residual,useful_life_days=life_days,available_at=available_at,evidence_sha256=evidence)
    row,new=FixedAsset056.objects.get_or_create(movement=movement,defaults={**values,'reviewed_by':actor})
    if any(getattr(row,k)!=v for k,v in values.items()):raise ValueError('Asset terms already registered differently; reviewed correction required')
    return row

@transaction.atomic
def post_depreciation(*,actor,asset_id,cutoff,evidence):
    check(actor,'asset depreciation',cutoff,evidence);source_evidence(evidence)
    asset=FixedAsset056.objects.select_for_update().get(pk=asset_id)
    old=asset.depreciation_posts.filter(cutoff=cutoff).first()
    if old:
        if old.evidence_sha256!=evidence:raise ValueError('Depreciation evidence conflict')
        return old
    if AssetDisposal056.objects.filter(asset=asset).exists():raise ValueError('Asset already disposed; depreciation is closed')
    if asset.depreciation_posts.filter(cutoff__gt=cutoff).exists():raise ValueError('Historical depreciation requires separate reviewed adjustment')
    # Lock period closure before calculating and posting. The posting service also checks it.
    lock,_=FinanceClose.objects.get_or_create(pk=1);lock=FinanceClose.objects.select_for_update().get(pk=lock.pk)
    if lock.closed_before and cutoff<lock.closed_before:raise ValueError('Closed period; review current-period adjustment')
    target=depreciation_target(asset.cost_kobo,asset.residual_kobo,asset.useful_life_days,asset.available_at,cutoff)
    prior=0
    for row in asset.depreciation_posts.select_related('journal').prefetch_related('journal__lines'):
        if sorted((l.account,l.debit_kobo,l.credit_kobo) for l in row.journal.lines.all())!=sorted(depreciation_lines(row.amount_kobo,0)) or row.journal.occurred_at!=row.cutoff:
            raise ValueError('Depreciation journal mismatch; review required')
        prior+=row.amount_kobo
    lines=depreciation_lines(target,prior)
    if not lines:return None
    reference=f'asset-depreciation:{asset.pk}:{cutoff.astimezone(utc_timezone.utc).isoformat()}'
    journal=post_journal(reference=reference,occurred_at=cutoff,description='Reviewed straight-line asset depreciation',lines=lines)
    row=AssetDepreciation056.objects.create(asset=asset,cutoff=cutoff,journal=journal,amount_kobo=target-prior,evidence_sha256=evidence,reviewed_by=actor)
    record_event(key=f'finance:depreciation:{row.pk}',kind='finance.asset_depreciated',payload={'asset_id':asset.pk,'amount_kobo':row.amount_kobo})
    return row


@transaction.atomic
def dispose(*,actor,asset_id,disposed_at,evidence,statement_id=None):
    check(actor,'asset disposal',disposed_at,evidence);source_evidence(evidence)
    # Match an already recorded receipt, never initiate a sale or cash movement.
    statement=BankStatementLine.objects.select_for_update().get(pk=statement_id) if statement_id is not None else None
    asset=FixedAsset056.objects.select_for_update().get(pk=asset_id)
    old=AssetDisposal056.objects.filter(asset=asset).select_related('bank_movement').first()
    if old:
        if (old.disposed_at,old.evidence_sha256,old.bank_movement.statement_id if old.bank_movement_id else None)!=(disposed_at,evidence,statement_id):raise ValueError('Conflicting disposal already recorded')
        return old
    if disposed_at<asset.available_at or asset.depreciation_posts.filter(cutoff__gt=disposed_at).exists():raise ValueError('Disposal predates existing asset history')
    if statement:
        from .accounting055m import unmatched
        if statement.signed_kobo<=0 or statement.occurred_at!=disposed_at or not unmatched(BankStatementLine.objects.filter(pk=statement.pk)).exists():raise ValueError('Exact unmatched positive bank receipt at disposal time required')
    lock,_=FinanceClose.objects.get_or_create(pk=1);lock=FinanceClose.objects.select_for_update().get(pk=lock.pk)
    if lock.closed_before and disposed_at<lock.closed_before:raise ValueError('Disposal falls in a closed period')
    # Use existing verified depreciation path and preserve a complete atomic history.
    at=asset.depreciation_posts.filter(cutoff=disposed_at).first()
    if not at:post_depreciation(actor=actor,asset_id=asset_id,cutoff=disposed_at,evidence=evidence)
    target=depreciation_target(asset.cost_kobo,asset.residual_kobo,asset.useful_life_days,asset.available_at,disposed_at)
    prior=0
    for row in asset.depreciation_posts.select_related('journal').prefetch_related('journal__lines'):
        if sorted((l.account,l.debit_kobo,l.credit_kobo) for l in row.journal.lines.all())!=sorted(depreciation_lines(row.amount_kobo,0)) or row.journal.occurred_at!=row.cutoff:raise ValueError('Depreciation journal mismatch')
        prior+=row.amount_kobo
    if prior!=target:raise ValueError('Depreciation incomplete at disposal')
    proceeds=statement.signed_kobo if statement else 0
    journal=post_journal(reference=f'asset-disposal:{asset.pk}',occurred_at=disposed_at,description='Reviewed asset disposal',lines=disposal_lines(asset.cost_kobo,prior,proceeds))
    movement=BankMovement055m.objects.create(statement=statement,journal=journal,kind='asset_disposal',evidence_sha256=evidence,reviewed_by=actor) if statement else None
    row=AssetDisposal056.objects.create(asset=asset,journal=journal,bank_movement=movement,disposed_at=disposed_at,proceeds_kobo=proceeds,depreciation_kobo=prior,evidence_sha256=evidence,reviewed_by=actor)
    record_event(key=f'finance:asset_disposal:{asset.pk}',kind='finance.asset_disposed',payload={'asset_id':asset.pk,'proceeds_kobo':proceeds})
    return row


def summary():
    assets=FixedAsset056.objects.filter(disposal__isnull=True)
    cost=assets.aggregate(n=Sum('cost_kobo'))['n'] or 0
    posted=AssetDepreciation056.objects.filter(asset__in=assets).aggregate(n=Sum('amount_kobo'))['n'] or 0
    return {'registered_assets':assets.count(),'disposed_assets':AssetDisposal056.objects.count(),'unregistered_purchases':BankMovement055m.objects.filter(kind='equipment_purchase',fixedasset056__isnull=True).count(),'cost_kobo':cost,'depreciation_kobo':posted,'carrying_kobo':cost-posted,'scope':'Active registered purchases only; disposed assets retained in audit history. No revaluation supported.'}
