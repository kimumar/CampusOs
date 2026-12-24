"""Recover a missing original quote only with an exact provider HMAC match.
A staged report supplies financial provenance, not a student's identity.
"""
import hmac,re
from urllib.parse import quote
from cwic.models import DomainEvent,FinanceAttachment
from .models import StudentUser,GooglePurchaseM01
from .google_billing_m01 import publisher,binding
from .google_earnings_stage_r47 import KIND


def recover_from_staged(oid,data):
    reports=list(DomainEvent.objects.filter(kind=KIND,payload__orders__isnull=False).order_by('-pk')[:100])
    report=next((r for r in reports if oid in r.payload['orders']),None)
    if not report:raise ValueError('Original staged provider report required')
    sub=publisher('GET','/purchases/subscriptionsv2/tokens/'+quote(data['purchaseToken'],safe=''))
    ident=(sub.get('externalAccountIdentifiers') or {}).get('obfuscatedExternalAccountId')
    if not isinstance(ident,str) or not re.fullmatch(r'[a-f0-9]{64}',ident):raise ValueError('No independently verifiable ownership')
    users=list(StudentUser.objects.filter(is_staff=False,is_superuser=False,email_verified=True).order_by('pk')[:501])
    if len(users)>500:raise ValueError('Bounded ownership search requires assisted review')
    matches=[u for u in users if hmac.compare_digest(binding(u),ident)]
    if len(matches)!=1:raise ValueError('No unique provider-confirmed account')
    attachment=FinanceAttachment.objects.select_related('uploaded_by').get(sha256=report.payload['evidence'])
    from .google_history_assisted_r46 import recover
    order=recover(attachment.uploaded_by,oid,matches[0].pk,attachment.sha256,'Staged provider report and unique exact provider account binding.')
    return GooglePurchaseM01.objects.get(pk=order.purchase_id)
