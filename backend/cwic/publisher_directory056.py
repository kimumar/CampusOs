"""Trusted directory -> same-host permission declaration -> existing dual engines.
No arbitrary web crawling. No permission inferred from public availability or robots alone.
"""
import json
import os
import secrets
from datetime import timedelta
from urllib.parse import urlsplit
from django.db import transaction
from django.utils import timezone
from .models import CareerPublisherDirectory056
from .publisher_directory_rules056 import directory_urls, digest_url, directory_rows, manifest_rows
from .autonomous_source_rules056 import grants
from .shared_source055n import retrieve
from .source_cache_rules056 import scope_key


def configured_urls():
    return directory_urls(os.environ.get('CW_CAREER_TRUSTED_DIRECTORIES',''))


def available_grants(now):
    urls = configured_urls()
    if not urls:
        return []
    allowed = {digest_url(url):url for url in urls}
    output = []
    for row in CareerPublisherDirectory056.objects.filter(key__in=allowed, valid_until__gt=now, checked_at__lte=now):
        if row.url != allowed[row.key]:
            continue
        # Corrupt or malformed stored declarations never authorize retrieval.
        try:
            # Validate per publisher: one overlapping/expired declaration must not poison unrelated ones.
            if not isinstance(row.declarations,list) or len(row.declarations)>48:continue
            validated=[]
            for declaration in row.declarations:
                validated.extend(grants(json.dumps([declaration]),now))
            output.extend(validated)
        except (ValueError,TypeError,KeyError,AttributeError):
            continue
    return output


def read_public(url):
    from .autonomous_opportunities056 import robots_allows
    if not robots_allows(url):
        raise ValueError('Directory or permission manifest disallows retrieval')
    return retrieve(url,{urlsplit(url).hostname},'json',fresh=True,scope=scope_key('opportunities',url,['directory-declaration']))


def refresh():
    urls = configured_urls()
    if not urls:
        return {'configured':0,'checked':0,'approved_declarations':0}
    now = timezone.now()
    # One directory per run; each may list at most 12 publishers. A lease fences stale concurrent commits.
    for url in urls:
        CareerPublisherDirectory056.objects.get_or_create(key=digest_url(url),defaults={'url':url})
    from django.db.models import F,Q
    row = CareerPublisherDirectory056.objects.filter(key__in=[digest_url(u) for u in urls]).filter(Q(lease_until__isnull=True)|Q(lease_until__lte=now)).order_by(F('attempted_at').asc(nulls_first=True),'key').first()
    if row is None:
        return {'configured':len(urls),'checked':0,'busy':True}
    token=secrets.token_hex(16)
    if CareerPublisherDirectory056.objects.filter(pk=row.pk).filter(Q(lease_until__isnull=True)|Q(lease_until__lte=now)).update(probe_token=token,lease_until=now+timedelta(minutes=20),attempted_at=now)!=1:
        return {'configured':len(urls),'checked':0,'busy':True}
    try:
        if row.url not in urls or digest_url(row.url)!=row.key:
            raise ValueError('Directory identity changed')
        identities=directory_rows(read_public(row.url))
        declarations=[]; rejected=0
        for identity in identities:
            try:
                declarations.extend(manifest_rows(read_public(identity['manifest_url']),identity,timezone.now()))
            except Exception:
                rejected+=1
        # A complete directory read replaces the snapshot, including removals and failed manifests.
        with transaction.atomic():
            locked=CareerPublisherDirectory056.objects.select_for_update().filter(pk=row.pk,probe_token=token).first()
            if not locked or locked.url not in configured_urls():
                return {'configured':len(urls),'checked':0,'stale':True}
            finished=timezone.now()
            locked.declarations=declarations;locked.checked_at=finished;locked.valid_until=finished+timedelta(hours=6)
            locked.publisher_count=len(identities);locked.rejected_count=rejected;locked.last_error='';locked.probe_token='';locked.lease_until=None
            locked.save(update_fields=['declarations','checked_at','valid_until','publisher_count','rejected_count','last_error','probe_token','lease_until'])
        return {'configured':len(urls),'checked':1,'publishers':len(identities),'approved_declarations':len(declarations),'rejected_publishers':rejected}
    except Exception as exc:
        # Fail closed: a directory that can no longer be verified cannot supply active permission.
        CareerPublisherDirectory056.objects.filter(pk=row.pk,probe_token=token).update(valid_until=timezone.now(),last_error=type(exc).__name__[:100],probe_token='',lease_until=None)
        raise


def metrics(now):
    try:urls=configured_urls()
    except (ValueError,TypeError,KeyError):return {'configured':None,'current':0,'error':None,'publishers':0,'rejected':0,'configuration_error':True}
    rows=CareerPublisherDirectory056.objects.filter(key__in=[digest_url(u) for u in urls]) if urls else CareerPublisherDirectory056.objects.none()
    return {'configured':len(urls),'current':rows.filter(valid_until__gt=now,checked_at__lte=now).count(),'error':rows.exclude(last_error='').count(),'publishers':sum(r.publisher_count for r in rows.filter(valid_until__gt=now,checked_at__lte=now)),'rejected':sum(r.rejected_count for r in rows.filter(valid_until__gt=now,checked_at__lte=now))}
