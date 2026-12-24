"""Reuse existing bounded KnowledgeSnapshot056 rows. No schema or worker addition.
Only an operator-side reviewed import can write; student requests read exact grants.
Eight deterministic slots limit stored canonical payload to 4,096,000 bytes.
This is a server payload bound, not a measured installed-device storage size.
"""
import os
from django.db import transaction
from django.utils import timezone
from .models import KnowledgeSnapshot056
from .academic_knowledge_r300 import grants, slot_key, grant_key, prepare, reviewed_rows, select, STATUS


def configured(now):
    try:return grants(os.environ.get('CW_REVIEWED_ACADEMIC_PACKS_R300',''),now)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError) as exc:raise ValueError('invalid reviewed knowledge registry') from exc


def registry_stamp(now):
    return tuple(sorted((slot,grant_key(g)) for slot,g in configured(now).items()))


def import_reviewed(slot,raw,*,expected_stamp=None):
    now=timezone.now(); g=configured(now).get(slot)
    if g is None or expected_stamp is not None and grant_key(g)!=expected_stamp: raise ValueError('reviewed grant unavailable')
    pack=prepare(raw,g,now); key=slot_key(slot); stamp=grant_key(g)
    with transaction.atomic():
        row,created=KnowledgeSnapshot056.objects.get_or_create(feed_key=key,defaults={'grant':stamp,'publisher':'Reviewed academic pack','checked_at':now,'status':STATUS,'rows':[]})
        row=KnowledgeSnapshot056.objects.select_for_update().get(pk=row.pk)
        latest=configured(timezone.now()).get(slot)
        if latest is None or grant_key(latest)!=stamp: raise ValueError('grant changed')
        if not created and row.status!=STATUS: raise ValueError('snapshot namespace collision')
        if not created and row.checked_at>now: raise ValueError('newer import exists')
        row.grant=stamp; row.publisher='Reviewed academic pack'; row.checked_at=now; row.status=STATUS
        row.rows=[{'pack':pack.decode('utf-8')}]; row.rejected=0; row.save()
    return {'slot':slot,'bytes':len(pack),'pack_sha256':g['sha256']}


def lookup(topic, now=None):
    # Use the same fail-closed complete projection as local public knowledge.
    # A missing active snapshot could conceal conflicting evidence in either tier.
    import json
    from .academic_distribution_r301 import snapshot
    bundle=snapshot(now)
    obj=json.loads(bundle['payload'])
    records=obj['records'] if obj['schema']==1 else [r for p in obj['partitions'] for r in p['records']]
    return select(topic,records)


def timestamp_reviewed(g):
    from .academic_knowledge_pack_r299 import timestamp
    return timestamp(g['reviewed_at'])


def fetch_reviewed(slot, *, transport=None):
    """Operator-only fetch path. Disabled absent separate explicit approval.
    No student query or private material is ever sent. Changed bytes require
    a new review; failed retrieval cannot replace an existing snapshot.
    """
    from .academic_knowledge_r300 import acquisition_plan, PROVIDERS
    from .source_cache_rules056 import scope_key
    now=timezone.now(); registry=configured(now); g=registry.get(slot)
    if os.environ.get('CW_REVIEWED_ACADEMIC_FETCH_R300','')!='1' or g is None:
        raise ValueError('reviewed external acquisition not enabled')
    plan=acquisition_plan(registry,[slot],now); url=plan['url']; stamp=plan['grant_sha256']
    if transport is None:
        from .shared_source055n import retrieve
        transport=retrieve
    raw=transport(url,set(PROVIDERS[g['provider']]),'json',fresh=True,scope=scope_key('knowledge',url,stamp))
    latest=configured(timezone.now()).get(slot)
    if os.environ.get('CW_REVIEWED_ACADEMIC_FETCH_R300','')!='1' or latest is None or grant_key(latest)!=stamp:
        raise PermissionError('acquisition permission changed')
    return import_reviewed(slot,raw,expected_stamp=stamp)
