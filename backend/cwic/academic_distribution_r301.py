"""Bounded, topic-independent delivery of reviewed public knowledge only.
No query, notes, provider request, generation, or independent quota is involved.
The entire eligible set is delivered or withheld: truncation could hide conflicts.
"""
import re
import unicodedata
from datetime import timedelta
from .academic_knowledge_r300 import canonical,digest,reviewed_rows,grant_key,slot_key,STATUS
from .academic_knowledge_pack_r299 import timestamp
MAX_BYTES=128_000
MAX_ROWS=512
# R302: retain the old small-set projection contract; expanded envelope is atomic.
MAX_SET_BYTES=768_000
MAX_SET_ROWS=2048
MAX_PARTITIONS=16
LEASE=timedelta(minutes=15)


def project(active,snapshots,now,*,expanded=False):
    rows=[]; keys={slot_key(s):g for s,g in active.items()};seen=set();valid=set()
    for row in snapshots:
        key=row.feed_key;g=keys.get(key)
        if g is None:continue
        if key in seen:valid.discard(key);continue
        seen.add(key)
        if row.status!=STATUS or row.grant!=grant_key(g):continue
        if not timestamp(g['reviewed_at'])<=row.checked_at<=now:continue
        try:
            if not isinstance(row.rows,list) or len(row.rows)!=1 or set(row.rows[0])!={'pack'}:continue
            rows.extend(reviewed_rows(row.rows[0]['pack'].encode('utf-8'),g,now));valid.add(key)
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):continue
    # Canonicalize display keys only, retaining exact reviewed source bytes in storage.
    if expanded:
        rows=[{**r,'topic':unicodedata.normalize('NFC',r['topic']),'discipline':unicodedata.normalize('NFC',r['discipline'])} for r in rows]
        # Only identical provenance-bearing records may be deduplicated.
        rows=list({canonical(r):r for r in rows}.values())
    rows.sort(key=lambda r:(r['provider'],r['source_url'],r['id'],r['pack_sha256'],canonical(r)))
    # Missing active slots may conceal contradictory material: fail closed.
    if valid!=set(keys):rows=[]
    payload=canonical({'schema':1,'records':rows})
    if len(rows)>MAX_ROWS or len(payload)>MAX_BYTES:
        payload=partition_payload(rows) if expanded else None
        if payload is None:payload=canonical({'schema':1,'records':[]});rows=[]
    expiry=min([now+LEASE]+[timestamp(r['expires_at']) for r in rows])
    return {'payload':payload.decode('utf-8'),'digest':digest(payload),'expires_at':int(expiry.timestamp())}


def partition_payload(rows):
    """Every partition is included, or no record is delivered. No topic leaves device.

    Stable source order and exact outer digest bind the whole reviewed set. Byte
    limits apply to the serialized inner and outer payloads, not estimates.
    """
    if not 0<len(rows)<=MAX_SET_ROWS:return None
    partitions=[];part=[];size=len(b'{"records":[]}')
    for row in rows:
        row_size=len(canonical(row));addition=row_size+(1 if part else 0)
        if part and (size+addition>MAX_BYTES or len(part)>=MAX_ROWS):
            partitions.append({'records':part});part=[];size=len(b'{"records":[]}');addition=row_size
        if size+addition>MAX_BYTES:return None
        part.append(row);size+=addition
    if part:partitions.append({'records':part})
    if len(partitions)>MAX_PARTITIONS:return None
    raw=canonical({'schema':2,'partitions':partitions})
    return raw if len(raw)<=MAX_SET_BYTES else None


def snapshot(now=None):
    from django.utils import timezone
    from .academic_knowledge_store_r300 import configured,registry_stamp
    from .models import KnowledgeSnapshot056
    now=now or timezone.now();active=configured(now);stamp=tuple(sorted((s,grant_key(g)) for s,g in active.items()))
    result=project(active,KnowledgeSnapshot056.objects.filter(feed_key__in=[slot_key(s) for s in active],status=STATUS),now,expanded=True)
    if registry_stamp(timezone.now())!=stamp:raise PermissionError('Knowledge review changed')
    return result


def delivery(user,authorize,request=None,*,known=None):
    from django.utils import timezone
    from .chat_service_r161 import owner,authority
    from .access056 import decisions
    if known is not None and (not isinstance(known,str) or not re.fullmatch(r'[a-f0-9]{64}',known)):raise ValueError('Invalid knowledge digest')
    if not authorize():raise PermissionError('Knowledge access changed')
    u=owner(user);auth=authority(u);paid=bool(decisions(u)['paid_access']);now=timezone.now();bundle=snapshot(now)
    result={**bundle,'account':str(u.pk),'epoch':str(u.browser_security_epoch),'paid':paid,'certificate':None}
    if request is not None:
        # Only the existing proof-bound native session can obtain an offline lease.
        import os
        from django.db import transaction
        from django.conf import settings
        from accounts.offline_allowance_r99 import _verified_session
        from .distribution055f import offline_allowed
        from .models import TrustAccountState
        from .keyring055e import keyring
        from .signing import issue
        token=request.auth
        if getattr(settings,'CW_REQUEST_PROOF_REQUIRED',False) and token and token.get('cw_sid') and offline_allowed(getattr(settings,'CW_TRUST_DISTRIBUTION','store')):
            with transaction.atomic():
                session=_verified_session(request,u,now);ring=keyring(os.environ)
                version=TrustAccountState.objects.filter(user=u).values_list('entitlement_version',flat=True).first() or 1
                expiry=min(now+LEASE,session.expires_at,now+timedelta(seconds=bundle['expires_at']-int(now.timestamp())))
                if ring and int(expiry.timestamp())>int(now.timestamp()):
                    kid,key=ring
                    result['expires_at']=int(expiry.timestamp())
                    result['certificate']=issue(key,account=str(u.pk),device_key_id=token.get('cw_device'),key_id=kid,now=now,paid_until=expiry,scope=['knowledge:r301','ksha:'+bundle['digest'],'ktier:'+('plus' if paid else 'free')],entitlement_version=version,hours=1)
    fresh=snapshot()
    latest=owner(u)
    if not authorize() or authority(latest)!=auth or bool(decisions(latest)['paid_access'])!=paid or fresh['digest']!=bundle['digest'] or min(result['expires_at'],fresh['expires_at'])<=int(timezone.now().timestamp()):raise PermissionError('Knowledge review or access changed')
    result['expires_at']=min(result['expires_at'],fresh['expires_at'])
    if known==bundle['digest']:result['payload']=None
    return result


def partition_response(bundle, *, manifest=False, part=None, set_digest=None):
    """Authenticated callers only. A partition never authorizes a partial answer.

    All fragments are exact canonical bytes of the current complete projection.
    No student query is used to select them. A stale set cannot return fragments.
    """
    if type(manifest) is not bool or (manifest and part is not None):
        raise ValueError('Invalid knowledge partition request')
    if part is None and not manifest:
        if set_digest is not None: raise ValueError('Unexpected set digest')
        return bundle
    if part is not None and (type(part) is not str or not re.fullmatch(r'(?:[0-9]|1[0-5])',part) or set_digest!=bundle['digest']):
        raise PermissionError('Knowledge set changed or partition invalid')
    if manifest and set_digest is not None: raise ValueError('Unexpected set digest')
    if bundle['payload'] is None:
        if part is not None: raise ValueError('Missing knowledge partition')
        return bundle
    import json
    payload=json.loads(bundle['payload'])
    if payload['schema']!=2:
        if part is not None: raise PermissionError('Knowledge set changed')
        return bundle
    fragments=[canonical(p) for p in payload['partitions']]
    if part is not None:
        i=int(part)
        if i>=len(fragments):raise ValueError('Invalid knowledge partition')
        raw=fragments[i]
        return {k:bundle[k] for k in ('account','epoch','paid','digest','expires_at')}|{'index':i,'part_digest':digest(raw),'fragment':raw.decode('utf-8')}
    return {**bundle,'payload':None,'partition_manifest':[{'index':i,'digest':digest(raw),'bytes':len(raw)} for i,raw in enumerate(fragments)]}


def delivery_options(params):
    """Common web/native partition protocol; reject ambiguous requests before delivery."""
    known=params.get('known'); manifest=params.get('manifest'); part=params.get('part'); set_digest=params.get('set_digest')
    if manifest not in (None,'1') or (part is not None and (known is not None or manifest is not None)) or (part is None and set_digest is not None):
        raise ValueError('Invalid knowledge partition request')
    if part is not None and (not re.fullmatch(r'(?:[0-9]|1[0-5])',part) or not isinstance(set_digest,str) or not re.fullmatch(r'[a-f0-9]{64}',set_digest)):
        raise ValueError('Invalid knowledge partition descriptor')
    return {'known':known,'manifest':manifest=='1' and known is not None,'part':part,'set_digest':set_digest}
