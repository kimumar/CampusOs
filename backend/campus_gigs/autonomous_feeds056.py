"""Automatically qualify generic employer feeds covered by documented publisher policy.
Existing ATS/provider approvals and owner blocks remain under their original policies.
"""
from datetime import timedelta
from hashlib import sha256
from django.db import transaction, DatabaseError
from django.utils import timezone
from .models import JobSource,SourceEvidence037
from .autonomy_policy042 import owner_disabled,valid_row_shape
from .adapters036 import collect_authorized_feed
from .safety036 import Transport
from cwic.autonomous_source_rules056 import in_scope,score
from cwic.autonomous_opportunities056 import policies,robots_allows
from cwic.source_fence056 import same_recruitment_probe

MODE='automatic_publisher_scope056'

def allowed_digests(now):
    try:return [p['digest'] for p in policies(now) if p['domain']=='recruitment']
    except (ValueError,TypeError,KeyError):return []

def configured(source,ev,now):
    if (ev.details or {}).get('approval_mode')!=MODE:return True
    try:
        return not owner_disabled(ev) and any(p['digest']==ev.details.get('publisher_digest') and in_scope(source.base_url,p) and {'url':source.base_url,'format':source.access_method} in p['seeds'] for p in policies(now) if p['domain']=='recruitment')
    except (ValueError,TypeError,KeyError):return False

def qualify(limit=5):
    if type(limit) is not int or not 1<=limit<=10:raise ValueError('Invalid batch')
    now=timezone.now();stats=dict(seeded=0,approved=0,suspended=0,failed=0,checked=0)
    grants=[p for p in policies(now) if p['domain']=='recruitment']
    mapping={(s['url'],s['format']):p for p in grants for s in p['seeds']}
    for (url,fmt),p in mapping.items():
        with transaction.atomic():
            if JobSource.objects.filter(base_url=url).exists():continue
            name=(p['publisher'][:80]+' · '+sha256(url.encode()).hexdigest()[:16])
            s,created=JobSource.objects.get_or_create(name=name,defaults={'base_url':url,'access_method':fmt,'enabled':False,'distribution_permitted':False})
            if created:
                SourceEvidence037.objects.create(source=s,details={'approval_mode':MODE,'publisher_digest':p['digest']});stats['seeded']+=1
    q=SourceEvidence037.objects.filter(details__approval_mode=MODE).select_related('source').order_by('last_probe','pk')
    from accounts.worker_run056y import checkpoint, WorkerStop
    for ev in list(q):
        checkpoint()
        s=ev.source;p=mapping.get((s.base_url,s.access_method));old=ev.details or {}
        if owner_disabled(ev):continue
        if not p or old.get('publisher_digest')!=p['digest'] or (ev.permission_expires and ev.permission_expires<=now):
            with transaction.atomic():
                locked=JobSource.objects.select_for_update().get(pk=s.pk); evidence=SourceEvidence037.objects.select_for_update().get(pk=ev.pk)
                if owner_disabled(evidence) or not same_recruitment_probe(s,ev,locked,evidence):continue
                if locked.enabled or locked.distribution_permitted:
                    locked.enabled=False;locked.distribution_permitted=False;locked.save(update_fields=['enabled','distribution_permitted']);stats['suspended']+=1
                s=locked;ev=evidence
        if not p or stats['checked']>=limit:continue
        # Probe newly configured, changed, expired or failed grants; don't hammer healthy sources.
        if ev.last_probe and old.get('publisher_digest')==p['digest'] and ev.last_probe>now-timedelta(hours=12 if ev.status=='degraded' else 24) and (ev.status=='degraded' or (s.enabled and s.distribution_permitted and ev.permission_expires and ev.permission_expires>now)):continue
        stats['checked']+=1
        try:
            if not robots_allows(s.base_url):raise ValueError('Access policy denied')
            cfg={'provider':s.access_method,'host':p['host'],'url':s.base_url,'name':p['publisher']}
            t=Transport({p['host']},budget=3,timeout=8,delay=.25,max_bytes=2000000)
            result=collect_authorized_feed(cfg,t)
            valid=[r for r in result['candidates'] if valid_row_shape(r) and in_scope(r['application_url'],p)]
            points,ok=score(permission=True,authentic=True,robots=True,quality=bool(valid),relevance=bool(valid),reliable=not result.get('errors'),fresh=False)
            with transaction.atomic():
                source=JobSource.objects.select_for_update().get(pk=s.pk);current=SourceEvidence037.objects.select_for_update().get(pk=ev.pk)
                if owner_disabled(current) or not same_recruitment_probe(s,ev,source,current):continue
                live=next((g for g in policies(timezone.now()) if g['domain']=='recruitment' and g['digest']==p['digest'] and {'url':source.base_url,'format':source.access_method} in g['seeds']),None)
                if not live:continue
                source.enabled=source.distribution_permitted=ok;source.terms_checked_at=now if ok else None;source.last_error='' if ok else 'No usable feed rows';source.save(update_fields=['enabled','distribution_permitted','terms_checked_at','last_error'])
                current.status='connected' if ok else 'degraded';current.permission_url=p['permission_url'];current.permission_note=p['basis'];current.permission_expires=min(now+timedelta(days=7),p['expiry']) if ok else None;current.last_probe=now;current.raw_count=len(valid);current.details={**old,'publisher_digest':p['digest'],'publisher_name':p['publisher'],'qualification_score':points};current.save()
                stats['approved']+=int(ok)
        except (DatabaseError,WorkerStop):
            raise
        except Exception as exc:
            with transaction.atomic():
                source=JobSource.objects.select_for_update().get(pk=s.pk);current=SourceEvidence037.objects.select_for_update().get(pk=ev.pk)
                if owner_disabled(current) or not same_recruitment_probe(s,ev,source,current):continue
                source.enabled=source.distribution_permitted=False;source.last_error=type(exc).__name__;source.save(update_fields=['enabled','distribution_permitted','last_error'])
                current.status='degraded';current.last_probe=now;current.last_error=type(exc).__name__;current.save(update_fields=['status','last_probe','last_error'])
            stats['failed']+=1
    return stats
