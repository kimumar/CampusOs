"""Exact disposable scanner API surface; no caller-controlled hosts or provider requests."""
READS=('/api/v1/auth/me/','/api/v1/auth/profile/','/api/v1/auth/subscription/','/api/v1/auth/commerce/dashboard/','/api/v1/auth/commerce/earnings/','/api/v1/auth/commerce/withdrawals/','/api/v1/auth/commerce/policy-revision/','/api/v1/auth/growth/ambassadors/','/api/v1/auth/policies/')
# Writes in the isolated fixture have no live provider credentials. Intentionally invalid bodies.
WRITES=('/api/v1/auth/commerce/withdrawals/','/api/v1/auth/commerce/play/verify/','/api/v1/auth/commerce/play/reserve/','/api/v1/auth/growth/ambassadors/')

def openapi(base):
    if base!='http://127.0.0.1:18765':raise ValueError('Only isolated scanner target allowed')
    paths={p:{'get':{'responses':{'200':{'description':'OK'}}}} for p in READS}
    # Authenticated active scan limited to disposable finance operations with no configured gateways.
    for p in WRITES:paths.setdefault(p,{})['post']={'requestBody':{'required':True,'content':{'application/json':{'schema':{'type':'object','properties':{'action':{'type':'string'},'request_key':{'type':'string'},'amount_kobo':{'type':'integer'},'policy_revision':{'type':'string'}}}}}},'responses':{'400':{'description':'Invalid fixture request'},'403':{'description':'Denied'}}}
    return {'openapi':'3.0.3','info':{'title':'Isolated Campus Walk authenticated financial API','version':'2'},'servers':[{'url':base}],'paths':paths}
