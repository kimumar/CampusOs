"""Strict, bounded reviewed educational briefs. No generated news or copied article text."""
from datetime import timedelta
from urllib.parse import urlsplit

def valid_brief(title, body, publisher, url, published, expires, now):
    if not all(isinstance(x,str) and x.strip() and not any(ord(c)<32 for c in x) for x in (title,body,publisher,url)):
        return False
    if len(title)>64 or len(body)+len(publisher)+3>180 or len(url)>2048:
        return False
    try:
        u=urlsplit(url)
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.port not in (None,443):return False
        if not all(x is not None and x.utcoffset() is not None for x in (published,expires,now)):return False
        return published<=now<expires and now-published<=timedelta(hours=48) and expires-published<=timedelta(hours=48)
    except (ValueError,TypeError,AttributeError):return False
