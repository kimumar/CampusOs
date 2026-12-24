"""Atomic single-account change entry point for future finance and security callers."""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import expressions
from django.core.exceptions import ValidationError
from .trust_lifecycle055f import ENTITLEMENT_FIELDS

@transaction.atomic
def change_account(user_id, changes):
    # Callers must have independently authenticated and authorized the operation.
    # Do not expose as an API or accept a raw password; use set_password separately.
    if not isinstance(changes,dict) or not changes or not set(changes)<=ENTITLEMENT_FIELDS-{'password'}:
        raise ValidationError('Unsupported account security change')
    if any(isinstance(v,expressions.BaseExpression) for v in changes.values()):raise ValidationError('Expressions not permitted')
    user=get_user_model().objects.select_for_update().get(pk=user_id)
    for field,value in changes.items():
        field_object=user._meta.get_field(field)
        value=field_object.clean(value,user)
        setattr(user,field,value)
    user.save(update_fields=sorted(changes))
    return user
