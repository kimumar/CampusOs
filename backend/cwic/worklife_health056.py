"""Opt-in bounded canonical link checks. Never change catalogue or follow redirects."""
from .source_fetch051 import validate_url,resolve_public,PinnedConnection
from .policy import safe_worklife_url
from hashlib import sha256
from datetime import timezone as utc
from .source_admission_r97 import source_admission
from .optional_transport_r123 import reserve_exchange


def check_link(url):
    if not safe_worklife_url(url):return 'invalid'
    try:
        u=validate_url(url,{'worklife-tools.online'})
        with source_admission(u.hostname) as check:
            headers={'User-Agent':'CampusWalkLinkHealth/1','Accept-Encoding':'identity'}
            target=(u.path or '/')+('?' + u.query if u.query else '')
            reserve_exchange(check,target,headers)
            conn=PinnedConnection(u.hostname,resolve_public(u.hostname)[0])
            try:
                conn.request('HEAD',target,headers=headers)
                response=conn.getresponse();check()
                status=response.status
                if 200<=status<300:return 'reachable'
                if status in (404,410):return 'missing'
                if 300<=status<400:return 'redirect'
                return 'unknown'
            finally:conn.close()
    except (OSError,ValueError):return 'unknown'


def record_observation(pk,url,status,started):
    from django.db import transaction
    with transaction.atomic():
        from .models import WorkLifeTool,WorkLifeLinkDay056
        if status not in ('reachable','missing','redirect','unknown','invalid'):raise ValueError('Unknown link status')
        tool=WorkLifeTool.objects.select_for_update().filter(pk=pk,active=True,url=url).first()
        if tool is None:return False
        day=started.astimezone(utc.utc).date()
        row=WorkLifeLinkDay056.objects.filter(tool=tool,day=day).first()
        if row and row.checked_at>=started:return False
        WorkLifeLinkDay056.objects.update_or_create(tool=tool,day=day,defaults={'checked_at':started,'url_digest':sha256(url.encode()).hexdigest(),'status':status})
        return True


def scan():
    from django.utils import timezone
    from .models import WorkLifeTool,OperationRun
    prev=OperationRun.objects.filter(task='worklife_link_health').values_list('summary',flat=True).first() or {}
    cursor=prev.get('cursor',0)
    if type(cursor) is not int or cursor<0:cursor=0
    q=WorkLifeTool.objects.filter(active=True).order_by('pk')
    rows=list(q.filter(pk__gt=cursor).values_list('pk','url')[:5])
    if not rows:rows=list(q.values_list('pk','url')[:5])
    counts={k:0 for k in ('reachable','missing','redirect','unknown','invalid')}
    recorded=0
    for pk,url in rows:
        started=timezone.now();status=check_link(url);counts[status]+=1
        recorded+=int(record_observation(pk,url,status,started))
    return {'cursor':rows[-1][0] if rows else 0,'checked':len(rows),'recorded':recorded,**counts}
