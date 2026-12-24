"""Strict portable production configuration, no secret values in diagnostics."""
import re
from urllib.parse import urlsplit


def validate(env):
    errors=[]
    def required(key):
        v=env.get(key,'').strip()
        if not v or v.lower().startswith(('change-me','replace-me','example.invalid')):errors.append(key+' must be configured')
        return v
    def https(key):
        v=required(key)
        try:
            u=urlsplit(v)
            if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment or u.path not in ('','/') or u.port not in (None,443) or u.hostname.endswith('.invalid') or u.hostname in ('localhost','127.0.0.1'):raise ValueError()
            return u.hostname
        except ValueError:errors.append(key+' must be a public HTTPS origin');return None
    if env.get('DJANGO_DEBUG','0')!='0':errors.append('DJANGO_DEBUG must be 0')
    key=required('DJANGO_SECRET_KEY')
    if len(key)<50 or len(set(key))<10 or key.startswith(('django-insecure','unsafe-')):errors.append('DJANGO_SECRET_KEY must be a strong random value of at least 50 characters')
    domain=https('CAMPUS_WALK_PUBLIC_URL');front=https('FRONTEND_URL')
    if required('CW_API_DOMAIN')!=domain:errors.append('CW_API_DOMAIN must equal the API HTTPS hostname')
    hosts=[x.strip().lower() for x in required('DJANGO_ALLOWED_HOSTS').split(',') if x.strip()]
    if domain not in hosts or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?',h) for h in hosts):errors.append('DJANGO_ALLOWED_HOSTS must explicitly include the API hostname without wildcard')
    if env.get('CW_TRUSTED_PROXY')!='1':errors.append('CW_TRUSTED_PROXY=1 required behind the private Caddy proxy')
    if env.get('CAMPUSOS_TEST_EMAIL_FALLBACK'):errors.append('Test email fallback must not be enabled in production')
    if env.get('CW_DB_SSLMODE','require') not in ('require','verify-ca','verify-full','disable'):errors.append('CW_DB_SSLMODE invalid')
    if env.get('CW_DB_SSLMODE')=='disable' and (env.get('CW_DB_HOST')!='db' or env.get('CW_PRIVATE_DB_NETWORK')!='1'):errors.append('Unencrypted database allowed only on isolated Compose db network')
    for k in ('CW_DB_NAME','CW_DB_USER','CW_DB_PASSWORD','CW_DB_HOST','BREVO_API_KEY','BREVO_SENDER_EMAIL'):required(k)
    if len(env.get('CW_DB_PASSWORD',''))<24:errors.append('CW_DB_PASSWORD requires at least 24 characters')
    # Paystack remains an optional integration, but if enabled must have its real server secret.
    if env.get('CW_PAYMENTS_ENABLED','0')=='1':required('PAYSTACK_SECRET_KEY')
    try:
        if not 1<=int(env.get('CW_DB_PORT','5432'))<=65535:raise ValueError()
    except ValueError:errors.append('CW_DB_PORT invalid')
    if errors:raise ValueError('; '.join(errors))
    return {'api_host':domain,'frontend_host':front,'allowed_hosts':hosts}
