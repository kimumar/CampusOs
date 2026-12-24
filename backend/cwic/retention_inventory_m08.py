"""Read-only inventory for assisted deletion review. Never releases retained records.
Counts are internal; no row content, payment tokens, or student email exported.
"""
from django.contrib.auth import get_user_model
from .account_deletion_m08 import PRIVATE_MODELS


def inventory(user):
    if not isinstance(user,get_user_model()):raise ValueError('Concrete account required')
    from django.db import models
    results=[]; storage_fields=[]
    def collect_files(model,query):
        for f in model._meta.local_concrete_fields:
            if isinstance(f,models.FileField):
                count=query.exclude(**{f.name:''}).exclude(**{f.name+'__isnull':True}).count()
                if count:storage_fields.append({'model':model._meta.label_lower,'field':f.name,'count':count})
    collect_files(type(user),type(user)._base_manager.using(user._state.db).filter(pk=user.pk))
    # Hidden reverse relations include auto-created membership/permission tables.
    for rel in user._meta.get_fields(include_hidden=True):
        if not rel.auto_created or rel.concrete or not rel.is_relation or not (rel.one_to_many or rel.one_to_one):continue
        field=rel.field
        model=rel.related_model
        if not model or not field.concrete:continue
        label=model._meta.label_lower
        query=model._base_manager.using(user._state.db).filter(**{field.attname:user.pk})
        count=query.count()
        if count:collect_files(model,query)
        if count:
            results.append({'model':label,'field':field.name,'count':count,'classification':'private_candidate' if label in PRIVATE_MODELS else 'retention_or_shared_review'})
    from .models import DomainEvent
    from django.db.models.functions import Cast
    from accounts.campaign_checkout_rules_r66 import email_digest
    uid=str(user.pk)
    # Unlinked event data is not limited to the commercial prefix or top-level
    # entrant keys. Check exact account UUID anywhere in event payload/key,
    # current email and its documented checkout digest. Conservative substring
    # matches require assisted review; no payload or identity is returned.
    linked=DomainEvent.objects.using(user._state.db).annotate(_review_text=Cast('payload',output_field=models.TextField()))
    evidence=models.Q(_review_text__icontains=uid)|models.Q(key__icontains=uid)
    if user.email and user.email.strip():
        evidence|=models.Q(_review_text__icontains=user.email.strip())|models.Q(_review_text__icontains=email_digest(user.email))
    linked=linked.filter(evidence)
    # Restriction/restore suppression records intentionally survive erasure.
    # Only the exact account-bound audit kinds are excluded from blockers.
    suppressed=linked.filter(kind__in=('governance.account.deletion_restricted','governance.account.restore_suppressed'),payload__account_uuid=uid)
    suppression=suppressed.count()
    n=linked.exclude(pk__in=suppressed.values('pk')).count()
    if n:results.append({'model':'cwic.domainevent','field':'unlinked_identity_reference','count':n,'classification':'retention_or_shared_review'})
    return {'relations':sorted(results,key=lambda r:(r['model'],r['field'])),
            'direct_file_references':sorted(storage_fields,key=lambda r:(r['model'],r['field'])),
            'retained_access_suppression_events':suppression,
            'external_identity_links':sum(r['count'] for r in results if r['model']=='cwic.externalidentity'),
            'unlinked_data_review_required':True,'media_and_backup_review_required':True,
            'provider_review_required':True,'complete_erasure_authorized':False}
