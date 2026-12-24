"""Autopilot consumer; no paid search, no AI-generated claims, no unapproved redistribution."""
import os
from django.db import transaction
from django.utils import timezone
from .models import KnowledgeSnapshot056
from .knowledge_rules056 import policy,parse,eligible,visible_rows,SNAPSHOT_AGE,timestamp
from .shared_source055n import retrieve
from .source_cache_rules056 import scope_key


def configured(now):
    return policy(os.environ.get('CW_KNOWLEDGE_FEEDS',''),now)


def refresh():
    start=timezone.now();grants=configured(start);success=errors=accepted=rejected=0
    for grant in grants:
        try:
            raw=retrieve(grant['feed'],{grant['host']},grant['kind'],fresh=True,scope=scope_key('knowledge',grant['feed'],grant['grant']))
            rows,bad=parse(raw,grant,timezone.now());status='ok'
        except Exception:
            rows,bad,status=[],0,'error'
        at=timezone.now()
        current={g['key']:g for g in configured(at)}.get(grant['key'])
        if not current or current['grant']!=grant['grant']:continue
        with transaction.atomic():
            row,created=KnowledgeSnapshot056.objects.get_or_create(feed_key=grant['key'],defaults=dict(grant=grant['grant'],publisher=grant['publisher'],checked_at=start,status=status,rows=rows,rejected=bad))
            row=KnowledgeSnapshot056.objects.select_for_update().get(pk=row.pk)
            if not created and row.checked_at>=start:continue
            row.grant=grant['grant'];row.publisher=grant['publisher'];row.checked_at=start;row.status=status;row.rows=rows;row.rejected=bad;row.save()
        success+=status=='ok';errors+=status!='ok';accepted+=len(rows);rejected+=bad
    # Retain only current or recently checked public snapshots, no personal records.
    from datetime import timedelta
    KnowledgeSnapshot056.objects.filter(checked_at__lt=start-timedelta(days=7)).delete()
    if grants and not success and errors:raise RuntimeError('All knowledge feeds failed')
    return dict(configured=len(grants),successful=success,errors=errors,accepted=accepted,rejected=rejected)


def current(now):
    try:grants={g['key']:g for g in configured(now)}
    except (ValueError,TypeError,OverflowError):return []
    if not grants:return []
    rows=[]
    for snap in KnowledgeSnapshot056.objects.filter(feed_key__in=grants,checked_at__gte=now-SNAPSHOT_AGE):
        if not eligible(snap,grants[snap.feed_key],now):continue
        for row in snap.rows if isinstance(snap.rows,list) else []:
            try:
                expiry=min(timestamp(row['expires_at']),snap.checked_at+SNAPSHOT_AGE,grants[snap.feed_key]['until'])
                rows.append(dict(row,expires_at=expiry.isoformat()))
            except (ValueError,TypeError,KeyError,AttributeError,OverflowError):continue
    return visible_rows(rows,now)
