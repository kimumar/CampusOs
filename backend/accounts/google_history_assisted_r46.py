"""Owner-assisted expired latest order recovery without an original quote.

Require independent evidence, provider account HMAC and historical approved price.
Never infer ownership from email, order number, or payment amount alone.
"""
import hmac,re,uuid
from urllib.parse import quote
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from cwic.services import record_event
from cwic.models import DomainEvent
from cwic.finance055k import source_evidence
from .models import StudentUser,CampusBusinessSettings,CommerceReceiptM01,GooglePurchaseM01,GoogleOrderM01,GooglePurchaseReservationM01,SubscriptionPayment
from .google_billing_m01 import binding,publisher
from .google_live_m01 import configured
from .commerce_rules_m01 import token_digest,parse_google,INTRO_OFFER
from .google_order_rules_m01 import observe_order
from .google_tax_evidence_r45 import tax_breakdown,record_tax_evidence
from .rtdn_queue_rules_m01 import seal
from .google_price_evidence_r34 import record_price_authorization
from .pricing_m09_r30 import standard_paid_amount
from .business_m09 import owner,current
from .policy_runtime_m09 import digest as hash_value

KIND='finance.google_assisted_terminal_history_r46'


def _review_price(evidence):
    revision,policy=current(evidence['service_start'])
    if revision:
        expected=policy['intro_price_kobo'] if evidence['intro'] else policy['monthly_price_kobo']
        if evidence['amount_kobo']!=expected or evidence['intro'] and not policy['intro_enabled']:
            raise ValueError('Historical price differs from effective approved policy')
    elif not standard_paid_amount(evidence['amount_kobo'],intro=evidence['intro']):
        raise ValueError('No historical approved price evidence for this amount')
    return revision.pk if revision else None


def recover(actor,oid,student_id,evidence_sha,note):
    owner(actor)
    if not configured() or not getattr(settings,'CW_OWNER_MFA_REQUIRED',False):raise ValueError('Assisted history unavailable')
    if not isinstance(oid,str) or not re.fullmatch(r'GPA\.[A-Za-z0-9.\-]{1,100}',oid) or not isinstance(note,str) or not 10<=len(note.strip())<=240:
        raise ValueError('Exact order and written review required')
    source_evidence(evidence_sha)
    user=StudentUser.objects.get(pk=uuid.UUID(str(student_id)))
    if user.is_staff or user.is_superuser or not user.email_verified:raise ValueError('Verified student identity required')
    raw=publisher('GET','/orders/'+quote(oid,safe=''))
    token=raw.get('purchaseToken');token_hash=token_digest(token)
    values=observe_order(raw,order_id=oid,digest=token_hash)
    tax=tax_breakdown(raw,values);now=timezone.now()
    if values['state'] not in ('PROCESSED','PARTIALLY_REFUNDED','REFUNDED') or values['service_end']>now or values['event_at']>now:
        raise ValueError('Only funded terminal historical orders supported')
    sub=publisher('GET','/purchases/subscriptionsv2/tokens/'+quote(token,safe=''))
    if sub.get('linkedPurchaseToken') or sub.get('outOfAppPurchaseContext'):raise ValueError('Linked historical ownership requires original chain evidence')
    verified=parse_google(sub,binding(user),intro_allowed=True,now=now)
    if verified['test'] or verified['access'] or verified['state']!='SUBSCRIPTION_STATE_EXPIRED' or verified['order']!=oid or verified['expiry'] is None or not values['service_end']<=verified['expiry']<=now:
        raise ValueError('Exact expired latest Google order required')
    policy_id=_review_price(values)
    with transaction.atomic():
        CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
        user=StudentUser.objects.select_for_update().get(pk=user.pk)
        if user.is_staff or user.is_superuser or not user.email_verified:raise ValueError('Historical account eligibility changed')
        if not hmac.compare_digest(sub['externalAccountIdentifiers']['obfuscatedExternalAccountId'],binding(user)) or policy_id!=_review_price(values):raise ValueError('Historical account or price evidence changed')
        if GooglePurchaseReservationM01.objects.filter(purchase_digest=token_hash).exists() or GooglePurchaseReservationM01.objects.filter(user=user,state='open',created_at__lte=values['service_start']).exists():raise ValueError('Original checkout evidence exists; use the standard historical recovery')
        if CommerceReceiptM01.objects.filter(provider='google',reference=token_hash).exists() or GoogleOrderM01.objects.filter(order_id=oid).exists():raise ValueError('Google purchase already bound; use existing history refresh')
        others=GoogleOrderM01.objects.filter(purchase__receipt__user=user,purchase__receipt__sandbox=False)
        pay=SubscriptionPayment.objects.filter(user=user,verified=True,plan='monthly')
        if others.filter(service_start__lt=values['service_end'],service_end__gt=values['service_start']).exists() or pay.filter(service_starts_at__lt=values['service_end'],service_ends_at__gt=values['service_start']).exists():raise ValueError('Overlapping historical service period')
        if values['intro'] and (others.filter(intro=True).exists() or not verified['intro']):raise ValueError('Duplicate or conflicting historical introductory period')
        receipt=CommerceReceiptM01.objects.create(provider='google',reference=token_hash,user=user,sandbox=False,token_digest=token_hash,state=verified['state'],expires_at=verified['expiry'])
        purchase=GooglePurchaseM01.objects.create(receipt=receipt,ciphertext=seal(settings.CW_GOOGLE_RTDN_ENCRYPTION_KEY,token),latest_order=oid)
        order=GoogleOrderM01.objects.create(purchase=purchase,order_id=oid,reconciled_at=now,**values)
        record_tax_evidence(order,tax)
        from .google_price_evidence_r34 import order_identity
        review=record_event(key=f'google-assisted-history:{order.pk}',kind=KIND,payload={**order_identity(order),'user':str(user.pk),'policy':policy_id,'evidence':evidence_sha,'provider_account':binding(user),'provider_snapshot_sha256':hash_value({'order':oid,'token_digest':token_hash,'account':binding(user),'expiry':verified['expiry'].astimezone(__import__('datetime').timezone.utc).isoformat(),'state':verified['state']}),'actor':str(actor.pk),'reason':note.strip(),'entitlement_changed':False,'money_moved':False})
        record_price_authorization(order,'historical_review',policy_id=policy_id,readback_sha256=review.payload['provider_snapshot_sha256'])
        return order


def authorized(order,price_event):
    from .google_price_evidence_r34 import order_identity
    review=DomainEvent.objects.filter(key=f'google-assisted-history:{order.pk}',kind=KIND).first()
    if not review:return False
    p=review.payload
    try:
        source_evidence(p['evidence'])
        return bool(all(p.get(k)==v for k,v in order_identity(order).items()) and p['user']==str(order.purchase.receipt.user_id) and p['policy']==price_event['policy'] and p['provider_snapshot_sha256']==price_event['readback_sha256'] and order.purchase.receipt.state=='SUBSCRIPTION_STATE_EXPIRED' and p['provider_account']==binding(order.purchase.receipt.user) and p['provider_snapshot_sha256']==hash_value({'order':order.order_id,'token_digest':order.purchase.receipt.token_digest,'account':p['provider_account'],'expiry':order.purchase.receipt.expires_at.astimezone(__import__('datetime').timezone.utc).isoformat(),'state':order.purchase.receipt.state}) and p['entitlement_changed'] is False and p['money_moved'] is False)
    except (ValueError,TypeError,KeyError):return False
