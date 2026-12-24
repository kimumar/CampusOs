"""Internal owner-reviewed allocation evidence, not an OPay report schema."""
import re
from datetime import datetime, timezone
from .opay_contract_m51a import ORDER
from .campaign_settlement_rules_r67 import allocation

GROUPED_SETTLEMENT_CONTRACT_ACCEPTED = False


def require_grouped_contract():
    from .opay_live_m51a import require_contract
    require_contract()
    if GROUPED_SETTLEMENT_CONTRACT_ACCEPTED is not True:
        raise ValueError('OPay partial/grouped settlement contract not accepted')


def normalize(report, bank_digest, requested, statement_net):
    if type(report) is not dict or set(report) != {'digest','items'}:
        raise ValueError('Exact internal reviewed settlement report required')
    digest=report['digest'];items=report['items']
    if any(not isinstance(x,str) or not re.fullmatch(r'[0-9a-f]{64}',x) for x in (digest,bank_digest)) or digest==bank_digest:
        raise ValueError('Separate provider report and bank evidence required')
    if type(items) is not list or not 1<=len(items)<=100 or type(statement_net) is not int or not 0<statement_net<=10**12:
        raise ValueError('Positive itemized settlement only')
    normalized=[]
    for x in items:
        if type(x) is not dict or set(x) not in ({'campaign','order','paid_at','gross_total','fee_total','gross','fee'},{'agreement','order','paid_at','gross_total','fee_total','gross','fee'}):
            raise ValueError('Exact allocation fields required')
        if ('campaign' in x and (not isinstance(x['campaign'],str) or not re.fullmatch(r'[0-9a-f]{32}',x['campaign']))) or ('agreement' in x and (type(x['agreement']) is not int or x['agreement']<=0)) or not isinstance(x['order'],str) or not ORDER.fullmatch(x['order']):
            raise ValueError('Exact commercial or sponsorship identity and provider order required')
        if not isinstance(x['paid_at'],str) or len(x['paid_at'])>64:
            raise ValueError('Timezone-aware payment date required')
        try: at=datetime.fromisoformat(x['paid_at'].replace('Z','+00:00'))
        except (ValueError,OverflowError):raise ValueError('Invalid payment date') from None
        if at.utcoffset() is None:raise ValueError('Timezone-aware payment date required')
        g,f,n,part=(x[k] for k in ('gross_total','fee_total','gross','fee'))
        if any(type(v) is not int for v in (g,f,n,part)) or not 0<n<=g<=10**12 or not 0<=f<g or not 0<=part<n or part>f:
            raise ValueError('Exact positive gross and fee allocation required')
        normalized.append({**x,'paid_at':at.astimezone(timezone.utc).isoformat()})
    normalized.sort(key=lambda x: (0,x['campaign']) if 'campaign' in x else (1,x['agreement']))
    if len({('campaign',x['campaign']) if 'campaign' in x else ('agreement',x['agreement']) for x in normalized})!=len(normalized) or len({x['order'] for x in normalized})!=len(normalized):
        raise ValueError('Duplicate provider order or allocation identity')
    if [(x['campaign'],x['gross']) for x in normalized if 'campaign' in x]!=sorted(requested) or sum(x['gross']-x['fee'] for x in normalized)!=statement_net:
        raise ValueError('Reviewed allocations must equal request and bank net')
    return {'digest':digest,'items':normalized}


def require_allocation(item, prior, gross, fee):
    if item['gross']!=gross or item['fee']!=fee or allocation(item['gross_total'],item['fee_total'],prior,gross)!=fee:
        raise ValueError('Reviewed tranche fee differs from accounting allocation')
