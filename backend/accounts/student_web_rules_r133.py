"""Small, platform-neutral validation for the student browser workspace."""
from urllib.parse import urlsplit


def secure_origin(*, secure, debug, host, session_secure, session_http_only, csrf_secure):
    if secure:
        return bool(debug or (session_secure and session_http_only and csrf_secure))
    return bool(debug and host in ('localhost','127.0.0.1','[::1]'))


def catalogue_filters(params, sections):
    bounds={'section':20,'q':120,'arrangement':10,'eligibility':12,'department':160,'category':100,'pay':8,'offset':6}
    result={}
    for key,limit in bounds.items():
        value=params.get(key,'')
        if not isinstance(value,str) or len(value)>limit:
            raise ValueError('Invalid filter.')
        result[key]=value
    result['section']=result['section'] or 'recommended'
    result['offset']=result['offset'] or '0'
    if (result['section'] not in sections or result['arrangement'] not in ('','remote','hybrid','onsite') or
            result['eligibility'] not in ('','confirmed','potential') or result['pay'] not in ('','paid') or
            not result['offset'].isascii() or not result['offset'].isdigit() or int(result['offset'])>100000):
        raise ValueError('Invalid filter or page.')
    return result


def public_https_link(value):
    if not isinstance(value,str) or not value or len(value)>1200 or '\\' in value or any(ord(c)<33 or ord(c)==127 for c in value):
        return ''
    try:
        parsed=urlsplit(value)
        if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password:
            return ''
        if parsed.port is not None and parsed.port!=443:return ''
        return value
    except ValueError:return ''
