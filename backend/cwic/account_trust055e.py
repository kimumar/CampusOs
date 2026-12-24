from django.db.models import F
from .models import TrustAccountState

def bump_entitlement(user, *, using=None):
    # Caller must hold the account lock inside the security transaction.
    qs=TrustAccountState.objects.using(using or user._state.db or "default")
    row,_=qs.get_or_create(user_id=user.pk)
    qs.filter(pk=row.pk).update(entitlement_version=F('entitlement_version')+1)
