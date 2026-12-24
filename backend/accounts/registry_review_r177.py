"""Reviewed maintenance, no automatic crawling or identity reassignment."""
import hashlib,json
from datetime import date
from django.db import transaction
from cwic.models import University
from cwic.institution_registry_rules_r174 import reconcile,normalize
from . import campaigns_r64 as svc
from .business_m09 import owner
from .registry_review_rules_r177 import validate_refresh

def snapshot():
    h=hashlib.sha256();n=0
    for row in University.objects.order_by('pk').values('pk','name','code','registry_key','registry_metadata').iterator(chunk_size=100):
        h.update(json.dumps(row,sort_keys=True,ensure_ascii=False).encode());h.update(b'\n');n+=1
    return h.hexdigest(),{'records':n,'registry_digest':h.hexdigest()}

@transaction.atomic
def refresh(actor,args,revision,reason):
    owner(actor);svc.lock();list(University.objects.select_for_update().values_list('pk',flat=True));
    if snapshot()[0]!=revision:raise ValueError('Registry changed')
    rows=validate_refresh(args)['rows'];existing=[]
    for u in University.objects.all():
        if u.registry_metadata.get('merged_into_r177'):continue
        existing.append(dict(id=u.pk,name=u.name,code=u.code,registry_key=u.registry_key,aliases=u.registry_metadata.get('aliases',[])))
    changes=[]
    for pk,row in reconcile(rows,existing):
        if date.fromisoformat(row['reviewed_on'])>date.today():raise ValueError('Future review date')
        metadata={k:v for k,v in row.items() if k not in ('key','name')}
        metadata['review_basis']='owner-reviewed official source transcription; not automated fetch verification'
        if pk is None:
            u=University.objects.create(code=row['key'],registry_key=row['key'],name=row['name'],registry_metadata=metadata)
        else:
            u=University.objects.get(pk=pk)
            if u.registry_key and u.registry_key!=row['key']:raise ValueError('Canonical key cannot be replaced by refresh')
            metadata['aliases']=list(dict.fromkeys([*u.registry_metadata.get('aliases',[]),*metadata['aliases'],u.name,u.code]))
            u.registry_key=row['key'];u.name=row['name'];u.registry_metadata={**u.registry_metadata,**metadata};u.save(update_fields=['registry_key','name','registry_metadata'])
        changes.append({'id':u.pk,'source':row['source'],'key':row['key']})
    return svc.append('institution_refresh_r177','global',{'before':revision,'after':snapshot()[0],'changes':changes,'reason':reason},actor)

@transaction.atomic
def merge(actor,source,target,reason):
    owner(actor);svc.lock();rows={u.pk:u for u in University.objects.select_for_update().filter(pk__in=[source,target])}
    if source==target or len(rows)!=2:raise ValueError('Two distinct current institutions required')
    a,b=rows[source],rows[target]
    if any(x.registry_metadata.get('merged_into_r177') for x in (a,b)) or University.objects.filter(registry_metadata__merged_into_r177=source).exists():raise ValueError('Nested redirects require separate reconciliation')
    am,bm=a.registry_metadata,b.registry_metadata
    if am.get('ownership') and bm.get('ownership') and am['ownership']!=bm['ownership']:raise ValueError('Conflicting ownership requires review')
    # Preserve both IDs and historical authority; no membership or funding transfer.
    aliases=list(dict.fromkeys([*bm.get('aliases',[]),*am.get('aliases',[]),a.name,a.code,a.registry_key or '',am.get('abbreviation','')]))
    keys={normalize(x) for x in aliases if x}
    for u in University.objects.exclude(pk__in=[source,target]).iterator(chunk_size=100):
        if u.registry_metadata.get('merged_into_r177')==target:continue
        other={normalize(x) for x in [u.name,u.code,u.registry_key or '',u.registry_metadata.get('abbreviation',''),*u.registry_metadata.get('aliases',[])] if x}
        if keys&other:raise ValueError('Alias conflict with third institution')
    a.registry_metadata={**am,'merged_into_r177':target};a.save(update_fields=['registry_metadata'])
    b.registry_metadata={**bm,'aliases':[x for x in aliases if x]};b.save(update_fields=['registry_metadata'])
    return svc.append('institution_merge_r177',str(source),{'source':source,'canonical':target,'before_source':am,'before_target':bm,'reason':reason,'academic_authority_reassigned':False,'historical_contracts_rewritten':False},actor)
