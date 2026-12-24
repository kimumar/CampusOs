"""Paystack API requests use server-side credentials; browser response never grants access."""
import json
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError
from django.conf import settings

PAYSTACK_BASE = 'https://api.paystack.co'

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("Unexpected provider redirect")

class PaystackUnavailable(Exception):
    pass

def _call(method, endpoint, payload=None, *, commerce=False, allow_empty=False, allow_list=False):
    secret = getattr(settings,'PAYSTACK_SECRET_KEY','')
    if not secret:
        raise PaystackUnavailable('Paystack has not been configured.')
    if not (endpoint.startswith(('/transaction/initialize', '/transaction/verify/')) or commerce and _commerce_endpoint(method,endpoint)):
        raise PaystackUnavailable('Invalid Paystack endpoint.')
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(PAYSTACK_BASE+endpoint, data=data, method=method, headers={
        'Authorization':'Bearer '+secret, 'Content-Type':'application/json', 'Accept':'application/json'})
    try:
        with build_opener(ProxyHandler({}),NoRedirect()).open(req, timeout=12) as resp:
            raw=resp.read(262145)
        if len(raw)>262144:raise ValueError("Provider response too large")
        obj=json.loads(raw)
    except (HTTPError, URLError, ValueError, OSError) as exc:
        raise PaystackUnavailable('Payment provider temporarily unavailable.') from exc
    if isinstance(obj,dict) and obj.get('status') is True and allow_empty and obj.get('data') is None: return {}
    if allow_list and isinstance(obj,dict) and obj.get('status') is True and isinstance(obj.get('data'),list) and isinstance(obj.get('meta'),dict):
        return obj['data'],obj['meta']
    if not isinstance(obj,dict) or obj.get('status') is not True or not isinstance(obj.get('data'),dict):
        raise PaystackUnavailable('Unexpected response from payment provider.')
    return obj['data']

def checkout_configured():
    """New purchases only. Never block receipt verification or existing access."""
    key=getattr(settings,'PAYSTACK_SECRET_KEY','')
    if key.startswith('sk_live_'):
        return bool(not settings.DEBUG and all(getattr(settings,flag,False) for flag in (
            'CW_PAYSTACK_LIVE_CHECKOUT','CW_TRUST_REQUIRED','CW_OWNER_MFA_REQUIRED',
            'CW_SUBSCRIPTION_PROVIDER_ONLY','CWIC_CANDIDATE_ENABLED')))
    if key.startswith('sk_test_'):
        return bool(settings.DEBUG and getattr(settings,'CW_COMMERCE_SANDBOX',False))
    # Non-provider dummy keys used only by mocked development tests.
    return bool(settings.DEBUG and key)


def initialize(email, amount_kobo, reference, callback_url):
    from .payment_control_r176 import allows
    if not checkout_configured() or not allows('paystack'):
        raise PaystackUnavailable('New checkout is not authorized.')
    data = _call('POST','/transaction/initialize', {'email':email,'amount':amount_kobo,
        'currency':'NGN','reference':reference,'callback_url':callback_url,
        'channels':['card','bank','ussd','bank_transfer']})
    url=data.get('authorization_url','')
    from .provider_rules056 import checkout_url
    if not checkout_url(url):
        raise PaystackUnavailable('Untrusted checkout URL returned.')
    return url

def verify(reference):
    from urllib.parse import quote
    return _call('GET','/transaction/verify/'+quote(reference,safe=''))


def _commerce_endpoint(method,endpoint):
    import re
    if method=='GET' and re.fullmatch(r'/transaction/[1-9][0-9]{0,15}',endpoint):return True
    if method=='GET' and endpoint.startswith('/transaction?'):
        from urllib.parse import parse_qs
        query=parse_qs(endpoint.split('?',1)[1],strict_parsing=True)
        return set(query)=={'customer','status','perPage','page','from'} and len(query['customer'])==1 and query['customer'][0].isdigit() and int(query['customer'][0])>0 and len(query['status'])==1 and query['status'][0]=='success' and query['perPage']==['100'] and len(query['page'])==1 and query['page'][0].isdigit() and 1<=int(query['page'][0])<=100000 and len(query['from'])==1 and len(query['from'][0])>=10
    if method=='GET' and re.fullmatch(r'/(?:plan|subscription)\?perPage=50&page=[1-9][0-9]?(?:&customer=[1-9][0-9]{0,15})?',endpoint):return True
    if method=='POST' and endpoint=='/plan':return True
    if method=='PUT' and re.fullmatch(r'/plan/PLN_[A-Za-z0-9]+',endpoint):return True
    if method=='GET' and re.fullmatch(r'/bank/resolve\?account_number=[0-9]{10}&bank_code=[0-9]{2,6}',endpoint):return True
    return (method == 'GET' and bool(re.fullmatch(r'/(?:plan/PLN_|subscription/SUB_)[A-Za-z0-9]+',endpoint))) or (method == 'POST' and endpoint in ('/subscription','/subscription/disable'))

def commerce_call(method,endpoint,payload=None,*,allow_empty=False):
    from .paystack_live_m01 import configured
    if endpoint=='/plan' or '?' in endpoint or not _commerce_endpoint(method,endpoint) or not (getattr(settings,'PAYSTACK_SECRET_KEY','').startswith('sk_test_') or configured()):
        raise PaystackUnavailable('Subscription endpoint unavailable')
    return _call(method,endpoint,payload,commerce=True,allow_empty=allow_empty)


def plan_management_allowed():
    from .commerce_m01 import paystack_mode
    mode=paystack_mode()
    if mode=='test':return bool(settings.DEBUG and getattr(settings,'CW_COMMERCE_SANDBOX',False))
    return bool(mode=='live' and not settings.DEBUG and getattr(settings,'CW_PAYSTACK_LIVE_RENEWALS',False) and getattr(settings,'CW_TRUST_REQUIRED',False) and getattr(settings,'CW_OWNER_MFA_REQUIRED',False) and getattr(settings,'CW_SUBSCRIPTION_PROVIDER_ONLY',False) and getattr(settings,'CWIC_CANDIDATE_ENABLED',False))

def management_call(method,endpoint,payload=None,*,listing=False):
    if not plan_management_allowed() or not _commerce_endpoint(method,endpoint):raise PaystackUnavailable('Plan management unavailable')
    if method=='POST' and endpoint!='/plan':raise PaystackUnavailable('Management writes restricted to plan provisioning')
    if method=='PUT' and not endpoint.startswith('/plan/PLN_'):raise PaystackUnavailable('Management writes restricted to an existing plan')
    return _call(method,endpoint,payload,commerce=True,allow_list=listing)


def resolve_bank_account(bank_code,account_number):
    """Read-only Nigeria account resolution, explicitly enabled; no transfer access."""
    import re
    if settings.DEBUG or not getattr(settings,'CW_PAYOUT_BANK_RESOLVE_ENABLED',False) or not getattr(settings,'PAYSTACK_SECRET_KEY','').startswith('sk_live_') or not getattr(settings,'CW_OWNER_MFA_REQUIRED',False):raise PaystackUnavailable('Bank verification unavailable')
    if not isinstance(bank_code,str) or not re.fullmatch(r'[0-9]{2,6}',bank_code) or not isinstance(account_number,str) or not re.fullmatch(r'[0-9]{10}',account_number):raise ValueError('Invalid bank destination')
    try:return _call('GET','/bank/resolve?account_number='+account_number+'&bank_code='+bank_code,commerce=True)
    except PaystackUnavailable:raise PaystackUnavailable('Bank verification unavailable') from None
