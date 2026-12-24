"""Owner-initiated partner invitation; no shared passwords or plaintext credentials."""
import secrets
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.http import HttpResponseBadRequest, HttpResponse
from django.shortcuts import render,redirect
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode,urlsafe_base64_encode
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.views.decorators.http import require_http_methods
from .models import StudentUser,ReferralPartner

def invite_url(request, user):
    uid=urlsafe_base64_encode(str(user.pk).encode())
    token=default_token_generator.make_token(user)
    return request.build_absolute_uri('/partners/activate/%s/%s/'%(uid,token))

def send_invitation(request,partner):
    if not partner.owner_user or not partner.active or partner.owner_user.has_usable_password():return False
    url=invite_url(request,partner.owner_user)
    if not settings.DEBUG and not url.startswith('https://'):return False
    try:
        sent=send_mail('Activate your Campus Walk TV partner dashboard',
            'Welcome to Campus Walk. Create your private dashboard password using this secure link (expires automatically): '+url,
            getattr(settings,'DEFAULT_FROM_EMAIL','no-reply@campuswalk.invalid'),[partner.owner_user.email],fail_silently=False)
        return bool(sent)
    except Exception:return False

@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
def activate(request,uidb64,token):
    from .auth_input_r106 import token_value,password_value
    from .auth_throttles import browser_admit, VerifyThrottle, AuthLinkReadThrottle
    _,wait=browser_admit(request, AuthLinkReadThrottle if request.method=='GET' else VerifyThrottle)
    if wait:
        response=HttpResponse('Too many attempts. Please retry later.',status=429)
        response['Retry-After']=str(wait)
        return response
    if not token_value(uidb64) or not token_value(token):
        return HttpResponseBadRequest("Invalid or expired partner invitation.")
    try:
        uid=force_str(urlsafe_base64_decode(uidb64))
        user=StudentUser.objects.get(pk=uid,is_active=True)
    except (ValueError,TypeError,OverflowError,DjangoValidationError,StudentUser.DoesNotExist):
        user=None
    if not user or user.has_usable_password() or not ReferralPartner.objects.filter(owner_user=user,active=True).exists() or not default_token_generator.check_token(user,token):
        return HttpResponseBadRequest('Invalid or expired partner invitation. Contact Campus Walk support.')
    if request.method=='POST':
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError
        password=request.POST.get('password','')
        if not password_value(password):return HttpResponseBadRequest('Invalid password.')
        try:validate_password(password,user)
        except ValidationError as e:
            return render(request,'accounts/cw_partner_activate034.html',{'error':' '.join(e.messages)})
        with transaction.atomic():
            user=StudentUser.objects.select_for_update().filter(pk=user.pk).first()
            if not user or not user.is_active or user.has_usable_password() or not default_token_generator.check_token(user,token) or not ReferralPartner.objects.filter(owner_user=user,active=True).exists():
                return HttpResponseBadRequest('Invalid or expired partner invitation.')
            user.set_password(password);user.save(update_fields=['password'])
        from django.contrib.auth import get_backends
        user.backend=get_backends()[0].__class__.__module__+'.'+get_backends()[0].__class__.__name__
        login(request,user)
        return redirect('partner_dashboard')
    return render(request,'accounts/cw_partner_activate034.html')
