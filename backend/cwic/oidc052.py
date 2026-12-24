"""Verify OIDC assertions against fixed provider key endpoints, never client claims."""
import os,time
from django.core.cache import cache
import jwt
from .source_fetch051 import fetch_json
PROVIDERS={
 'google':('https://www.googleapis.com/oauth2/v3/certs',{'www.googleapis.com'},['https://accounts.google.com','accounts.google.com'],'CW_GOOGLE_CLIENT_IDS'),
 'apple':('https://appleid.apple.com/auth/keys',{'appleid.apple.com'},['https://appleid.apple.com'],'CW_APPLE_CLIENT_IDS'),
}
def verify_identity(provider,token,nonce):
    if provider not in PROVIDERS or not isinstance(token,str) or len(token)>16384:raise ValueError('Invalid identity assertion')
    url,hosts,issuers,env=PROVIDERS[provider];audiences=[s.strip() for s in os.environ.get(env,'').split(',') if s.strip()]
    if not audiences:raise ValueError('Identity provider not configured')
    header=jwt.get_unverified_header(token);kid=header.get('kid')
    if header.get('alg')!='RS256' or not isinstance(kid,str) or len(kid)>200:raise ValueError('Invalid identity signature header')
    name='cwic:oidc:keys:'+provider;keys=cache.get(name)
    if keys is None:
        keys=fetch_json(url,hosts);cache.set(name,keys,300)
    matches=[k for k in keys.get('keys',[]) if k.get('kid')==kid and k.get('kty')=='RSA' and k.get('use','sig')=='sig' and k.get('alg','RS256')=='RS256']
    if not matches and cache.add(name+':refresh',True,60):
        keys=fetch_json(url,hosts);cache.set(name,keys,300)
        matches=[k for k in keys.get('keys',[]) if k.get('kid')==kid and k.get('kty')=='RSA' and k.get('use','sig')=='sig' and k.get('alg','RS256')=='RS256']
    if len(matches)!=1:raise ValueError('Unknown identity signing key')
    claims=jwt.decode(token,jwt.PyJWK.from_dict(matches[0],algorithm='RS256').key,algorithms=['RS256'],audience=audiences,issuer=issuers,options={'require':['exp','iat','iss','aud','sub','nonce']},leeway=15)
    if claims.get('nonce')!=nonce or not isinstance(claims.get('sub'),str) or not 1<=len(claims['sub'])<=255:raise ValueError('Identity nonce or subject mismatch')
    aud=claims['aud'];azp=claims.get('azp')
    if (isinstance(aud,list) and len(aud)>1 or azp is not None) and azp not in audiences:raise ValueError('Unapproved authorized party')
    if time.time()-claims['iat']>600:raise ValueError('Identity assertion too old')
    return claims
