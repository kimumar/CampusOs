"""Fail closed for NEW commercial activation; never disable refund recovery."""
import hashlib,json
from pathlib import Path
from django.conf import settings
from django.db import DatabaseError
from .group_f_rules_r75 import SECURITY,envelope,digest,legal_ready


def activation_ready():
    if settings.DEBUG or not all(getattr(settings,k,False) is True for k in SECURITY) or getattr(settings,'CW_GROUP_F_RELEASE_ACCEPTED',False) is not True:return False
    try:
        receipt_path=Path(settings.CW_GROUP_F_RECEIPT_PATH)
        manifest_path=Path(settings.CW_GROUP_F_MANIFEST_PATH)
        pin=settings.CW_GROUP_F_RECEIPT_SHA256
        if not digest(pin) or not receipt_path.is_file() or not manifest_path.is_file() or receipt_path.stat().st_size>65536 or manifest_path.stat().st_size>2000000:return False
        raw=receipt_path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=pin:return False
        def unique(items):
            result={}
            for key,value in items:
                if key in result:raise ValueError('Duplicate receipt key')
                result[key]=value
            return result
        return envelope(json.loads(raw,object_pairs_hook=unique),hashlib.sha256(manifest_path.read_bytes()).hexdigest())
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):return False


def privacy_ready(user):
    from cwic.models import PolicyAcceptance
    from .legal_acceptance_m11_r35 import documents
    try:
        required={r.key:r.pk for r in documents() if r.key in ('terms','privacy')}
        accepted=set(PolicyAcceptance.objects.filter(user=user,document_id__in=required.values()).values_list('document_id',flat=True))
        return legal_ready(required,accepted)
    except DatabaseError:return False
