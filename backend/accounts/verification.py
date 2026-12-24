"""Six-digit verification codes; never store plaintext codes."""
import hmac
import secrets
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from .models import EmailVerificationCode, StudentUser
from django.db import transaction
from .auth_input_r106 import verification_code_value, verification_digest

CODE_TTL = timedelta(minutes=10)
RESEND_WAIT = timedelta(seconds=60)
MAX_ATTEMPTS = 5

def digest(user, code):
    return verification_digest(settings.SECRET_KEY,user.pk,user.email,code)

@transaction.atomic
def issue(user):
    current = StudentUser.objects.select_for_update().filter(pk=user.pk).first()
    if not current or current.email != user.email or not current.is_active or current.email_verified:
        return None
    user = current
    now = timezone.now()
    existing = EmailVerificationCode.objects.filter(user=user).first()
    if existing and existing.sent_at > now - RESEND_WAIT:
        return None
    code = f"{secrets.randbelow(1000000):06d}"
    EmailVerificationCode.objects.update_or_create(user=user, defaults={
        "code_hash":digest(user,code), "expires_at":now+CODE_TTL,
        "sent_at":now,"attempts":0,
    })
    return code

def check(user, code):
    with transaction.atomic():
        current = StudentUser.objects.select_for_update().filter(pk=user.pk).first()
        if not current or current.email != user.email or not current.is_active or current.email_verified or not verification_code_value(code):
            return False
        user = current
        record = EmailVerificationCode.objects.select_for_update().filter(user=user).first()
        if not record or timezone.now() >= record.expires_at or record.attempts >= MAX_ATTEMPTS:
            return False
        record.attempts += 1
        record.save(update_fields=["attempts"])
        if not hmac.compare_digest(record.code_hash,digest(user,code)):
            return False
        record.delete()
        return True

@transaction.atomic
def activate_code(user, code):
    current = StudentUser.objects.select_for_update().filter(pk=user.pk).first()
    if not current or not current.is_active or current.email_verified or current.email != user.email:
        return None
    if not check(current, code):
        return None
    from .trial_activation055e import activate_verified
    return activate_verified(current)

@transaction.atomic
def activate_link(user, token):
    from .tokens import email_verification_token
    from .trial_activation055e import activate_verified
    current = StudentUser.objects.select_for_update().filter(pk=user.pk).first()
    if not current or not current.is_active or current.email_verified or not email_verification_token.check_token(current, token):
        return None
    result = activate_verified(current)
    EmailVerificationCode.objects.filter(user=current).delete()
    return result
