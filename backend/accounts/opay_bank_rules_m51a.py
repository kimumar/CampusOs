"""Internal reviewed evidence format, NOT an OPay API or report schema."""
from datetime import datetime
import re
from .opay_contract_m51a import ORDER


def reviewed_credit(binding, success, *, order, gross, fee, net, statement_net,
                    paid_at, reserved_at, statement_at, report_digest, bank_digest):
    if binding.get('provider') != 'opay' or binding.get('environment') != 'live':
        raise ValueError('Live OPay invoice required')
    if not isinstance(order, str) or not ORDER.fullmatch(order) or success != {**binding, 'order': order, 'status': 'SUCCESS', 'voided': False}:
        raise ValueError('Exact independently verified order required')
    if any(type(n) is not int for n in (gross, fee, net, statement_net)) or gross != binding['amount_kobo'] or not 0 <= fee < gross or net != gross-fee or net != statement_net:
        raise ValueError('Reviewed gross, fee and net must match exact bank credit')
    if any(not isinstance(d, str) or not re.fullmatch('[0-9a-f]{64}',d) for d in (report_digest,bank_digest)) or report_digest == bank_digest:
        raise ValueError('Separate provider report and bank evidence required')
    if any(not isinstance(t, datetime) or t.utcoffset() is None for t in (paid_at,reserved_at,statement_at)) or not reserved_at.replace(microsecond=0) <= paid_at <= statement_at:
        raise ValueError('Payment and bank chronology conflict')
    return {'provider':'opay','reference':binding['reference'],'provider_id':order,
            'gross_kobo':gross,'fee_kobo':fee,'paid_at':paid_at.isoformat(),
            'net_kobo':net,'report_evidence':report_digest,'bank_evidence':bank_digest}


def reviewed_subscription_credit(binding, success, *, order, gross, fee, net, statement_net,
                                 verified_at, statement_at, report_digest, bank_digest):
    """Internal full-credit allocation; subscription reservation is not an invoice."""
    if binding.get('environment')!='live' or type(binding.get('payment')) is not int or binding['payment']<=0 or 'invoice' in binding or 'provider' in binding:
        raise ValueError('Exact live subscription reservation required')
    if not isinstance(binding.get('reference'),str) or not re.fullmatch(r'opay_[0-9a-f]{32}',binding['reference']):
        raise ValueError('OPay subscription reference required')
    if success!={**binding,'order':order,'status':'SUCCESS','voided':False}:
        raise ValueError('Independent original subscription success required')
    # Reuse exact money/evidence/chronology checks with a provider tag only after
    # the original subscription success and reservation have matched verbatim.
    b={**binding,'provider':'opay'}
    result=reviewed_credit(b,{**success,'provider':'opay'},order=order,gross=gross,fee=fee,net=net,
        statement_net=statement_net,paid_at=verified_at,reserved_at=verified_at,statement_at=statement_at,
        report_digest=report_digest,bank_digest=bank_digest)
    if statement_at<verified_at:raise ValueError('Bank credit predates verification')
    return {**result,'payment':binding['payment'],'account':binding['account'],'merchant':binding['merchant']}


def redacted_credit_summary(payload):
    """A review-queue projection, never proof of settlement or delivery."""
    if not isinstance(payload,dict):return None
    amounts=[payload.get(k) for k in ('gross_kobo','fee_kobo','net_kobo')]
    if any(type(n) is not int for n in amounts):return None
    gross,fee,net=amounts
    if not 0<=fee<gross or net!=gross-fee:return None
    return dict(zip(('gross_kobo','fee_kobo','net_kobo'),amounts))
