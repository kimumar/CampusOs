"""Read-only review of real provider order data; never grants access or posts cash."""
from .google_order_rules_m01 import parse_order
from .commerce_rules_m01 import token_digest
from .google_billing_m01 import publisher
from .google_promotions_m15_r12 import inspect
from .business_m09 import owner
import re

def review(actor,offer,order_id,amount_kobo):
    owner(actor)
    if not isinstance(order_id,str) or not re.fullmatch(r'GPA\.[A-Za-z0-9.\-]{1,100}',order_id):raise ValueError('Invalid provider order identifier')
    catalogue=inspect(actor,offer)
    data=publisher('GET','/orders/'+order_id)
    # Digest is derived from Google, not a client claim. This does NOT establish
    # student ownership. No token, provider body, or order ID returned to browser.
    digest=token_digest(data.get('purchaseToken'))
    parsed=parse_order(data,order_id=order_id,digest=digest,review_offer=offer,review_price_kobo=amount_kobo)
    # Catalogue and order price are independently read; a historical amount can
    # differ after a catalogue change, so never authorize it by current price.
    from .models import GooglePurchaseM01
    known=GooglePurchaseM01.objects.filter(receipt__provider='google',receipt__sandbox=False,receipt__reference=digest).exists()
    from .google_tax_evidence_r45 import tax_breakdown
    breakdown=tax_breakdown(data,parsed)
    return {**breakdown,'offer':offer,'catalogue_sha256':catalogue['catalogue_sha256'],'catalogue_price_kobo':catalogue['catalogue_price_kobo'],'catalogue_matches_order':catalogue['catalogue_price_kobo']==parsed['amount_kobo'],'known_token_binding':known,'order_state':parsed['state'],'gross_kobo':parsed['amount_kobo'],'tax_kobo':parsed['tax_kobo'],'refund_kobo':parsed['refund_kobo'],'developer_net_kobo':parsed['developer_net_kobo'],'service_start':parsed['service_start'].isoformat(),'service_end':parsed['service_end'].isoformat(),'ownership_verified':False,'settlement_verified':False,'purchase_supported':False,'financial_posting_performed':False}
