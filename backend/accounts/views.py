from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.tokens import default_token_generator
from .tokens import email_verification_token
from django.core.mail import send_mail
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from functools import wraps
from django.utils.html import escape
from django.db import transaction, IntegrityError
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes, authentication_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from .auth_throttles import LoginIPThrottle, reserve_password_attempt, password_verified, RegisterThrottle, VerifyThrottle, ResendThrottle, SessionStatusThrottle, RecoveryAccountThrottle
from .models import StudentUser, StudentProfile, ReferralPartner, PartnerReferralCode, ReferralAttribution, CampusBusinessSettings, StudentReferralCode, StudentReferralAttribution
from datetime import timedelta
from .verification import issue, activate_code, activate_link
from .auth_input_r106 import email_value, password_value, token_value, public_origin, verification_code_value
from .auth_throttles import VerificationAccountThrottle, ResendAccountThrottle
from .brevo_mail import send_code, send_message
from .serializers import RegistrationSerializer, ProfileSerializer
from .student_referrals import ensure_code

def auth_payload(view):
    @wraps(view)
    def checked(request, *args, **kwargs):
        from collections.abc import Mapping
        if not isinstance(request.data, Mapping):
            response=Response({"detail":"Expected a JSON object or form fields."},status=400)
        else:
            response=view(request,*args,**kwargs)
        response["Cache-Control"]="private, no-store"
        return response
    return checked

def _uid(user):
    return urlsafe_base64_encode(force_bytes(user.pk))

def _get_user(uid):
    if not token_value(uid):
        return None
    try:
        return StudentUser.objects.get(pk=force_str(urlsafe_base64_decode(uid)))
    except (ValueError, TypeError, OverflowError, DjangoValidationError, StudentUser.DoesNotExist):
        return None

def _password_reset_link(request, uid, token):
    from urllib.parse import urlencode
    base = getattr(settings, "PASSWORD_RESET_PUBLIC_BASE_URL", "").rstrip("/")
    if not base:
        if not settings.DEBUG:
            raise RuntimeError("PASSWORD_RESET_PUBLIC_BASE_URL must be configured for secure password resets")
        base = request.build_absolute_uri("/").rstrip("/")
    base = public_origin(base, settings.DEBUG)
    return f"{base}{reverse('password_reset_page')}?{urlencode({'uid': uid, 'token': token})}"


def _send_token(user, action, request=None):
    uid = _uid(user)
    token = (email_verification_token if action == "verify-email" else default_token_generator).make_token(user)
    url = (_password_reset_link(request, uid, token) if action == "reset-password"
           else f"{settings.FRONTEND_URL}/{action}?uid={uid}&token={token}")
    send_message(user.email, f"Campus Walk {action.replace('-', ' ')}",
                 f"Open this link to continue: {url}")

@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([RegisterThrottle])
@auth_payload
def register(request):
    from .business_m09 import current as business_policy
    _,business=business_policy()
    if not business['registration_enabled'] or business['maintenance_mode']:
        return Response({'detail':'Registration is temporarily unavailable. Please try again later.'},status=503)
    serializer = RegistrationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = dict(serializer.validated_data)
    referral_code = data.pop("referral_code", "")
    with transaction.atomic():
        from .legal_acceptance_m11_r35 import registration_proof,record_registration,locked
        locked()
        CampusBusinessSettings.current()
        CampusBusinessSettings.objects.select_for_update().get(pk=1)
        _,business=business_policy()
        if not business["registration_enabled"] or business["maintenance_mode"]:
            return Response({"detail":"Registration is temporarily unavailable."},status=503)
        if StudentUser.objects.filter(email__iexact=data["email"]).exists():
            return Response({"detail":"An account already exists with this email."},status=409)
        try:legal_ids=registration_proof(request.data.get('legal_acknowledgements'))
        except ValueError:return Response({'detail':'Review and accept the latest published Terms and Privacy Policy before registering.'},status=409)
        try:
            with transaction.atomic():
                user = StudentUser.objects.create_user(**data)
        except IntegrityError:
            if StudentUser.objects.filter(email__iexact=data["email"]).exists():
                return Response({"detail":"An account already exists with this email."},status=409)
            raise
        record_registration(user,legal_ids)
        StudentProfile.objects.create(user=user)
        ensure_code(user)
        if referral_code:
            partner = ReferralPartner.objects.filter(code=referral_code, active=True).first()
            if partner is None:
                alias = PartnerReferralCode.objects.select_related("partner").filter(
                    code=referral_code, active=True, partner__active=True).first()
                partner = alias.partner if alias else None
            if partner:
                ReferralAttribution.objects.create(user=user, partner=partner)
            else:
                invite = StudentReferralCode.objects.select_related('user').filter(code=referral_code,user__is_active=True,user__email_verified=True,user__is_staff=False,user__is_superuser=False).first()
                if invite and invite.user_id != user.pk:
                    from .referral_binding_m13 import register_referral
                    register_referral(user, invite.user)
    try:
        code = issue(user)
        if code is None:
            return Response({"message":"Account created. Use the most recent verification email or request a new code.","email":user.email},status=201)
        send_code(user.email, code)
    except Exception:
        # Keep the account so the user can retry, but do not pretend delivery succeeded.
        return Response({"detail":"Account created, but verification email delivery failed. Please request a new code shortly.","code":"verification_delivery_failed"}, status=503)
    return Response({"message":"We sent a 6-digit code to your email.", "email":user.email}, status=status.HTTP_201_CREATED)

@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([VerifyThrottle])
@auth_payload
def verify_email(request):
    user = _get_user(request.data.get("uid", ""))
    token = request.data.get("token", "")
    user = activate_link(user, token) if user and token_value(token) else None
    if not user:
        return Response({"detail":"Invalid or expired verification link."}, status=400)
    from .trial_activation055e import verification_message
    return Response({"message":verification_message(user)})

@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([LoginIPThrottle])
@auth_payload
def login(request):
    if getattr(settings,"CW_TRUST_REQUIRED",False):
        return Response({"detail":"Update Campus Walk and use trusted device login."},status=403)
    email = email_value(request.data.get("email"))
    password = request.data.get("password", "")
    if not email or not password_value(password):
        return Response({"detail":"Invalid credentials."},status=401)
    reserve_password_attempt(request)
    user = authenticate(request, email=email, password=password)
    if user:
        password_verified(request)
    if user and getattr(settings,"CW_OWNER_MFA_REQUIRED",False) and (user.is_staff or user.is_superuser):
        return Response({"detail":"Use the owner browser portal."},status=403)
    if user is None:
        return Response({"detail":"Invalid credentials."}, status=401)
    if not user.email_verified:
        return Response({"detail":"Verify your email before logging in.","code":"email_verification_required"}, status=403)
    from .legacy_sessions_r57 import start
    return Response(start(user))

@api_view(["GET"])
@permission_classes([IsAuthenticated])
@throttle_classes([SessionStatusThrottle])
@transaction.atomic
def me(request):
    user = StudentUser.objects.select_for_update().filter(pk=request.user.pk,is_active=True,email_verified=True).first()
    if user is None:return Response(status=403)
    profile, _ = StudentProfile.objects.get_or_create(user=user)
    business = CampusBusinessSettings.current()
    from .subscription055i import status
    subscription = status(user,business)
    from cwic.subscription_rules055i import latest_expiry
    from .legal_acceptance_m11_r35 import pending
    from .remote_m11_r12 import current as remote_controls
    from .remote_content_m11_r35 import notices
    from .business_m09 import designated_ambassador
    response = Response({
        "ambassador_designated": designated_ambassador(user),
        "remote_contextual_notices":notices()["notices"],
        "remote_disabled_notifications":remote_controls()[1]["disabled_notifications"],
        "pending_legal_acknowledgements":pending(user),
        "id":str(user.pk), "email":user.email, "email_verified":user.email_verified,
        "trial_started_at":user.trial_started_at, "trial_ends_at":user.trial_ends_at,
        "paid_until":latest_expiry(user.paid_until,user.google_paid_until), "complimentary_until":user.complimentary_until, "sponsored_until":user.sponsored_until,
        "complimentary_lifetime":user.complimentary_lifetime,
        "academic_access":subscription["academic_access"],
        "subscription":subscription,
        "offline_hours":subscription["offline_hours"],
        "cwic_available":getattr(settings,"CWIC_CANDIDATE_ENABLED",False),
        "opportunities_available":getattr(settings,"CWIC_CANDIDATE_ENABLED",False) or getattr(settings,"CW_OPPORTUNITIES_ENABLED",False),
        "monthly_intro_price_ngn":subscription["monthly_intro_price_ngn"],
        "monthly_price_ngn":subscription["monthly_price_ngn"],
        "quarterly_price_ngn":business.quarterly_price_ngn,
        "monthly_sales_enabled":subscription["monthly_sales_enabled"],
        "quarterly_sales_enabled":False,
        "announcement":business.announcement,
        "profile":ProfileSerializer(profile).data,
    })
    from .remote_enforcement_m11_r36 import fresh_content_state
    fresh=fresh_content_state(user,"account",rights=True)
    if fresh is None:return Response(status=403)
    if any(fresh[k]!=subscription[k] for k in ("paid_access","academic_access","state","features","expires_at","paid_expires_at")):return Response({"detail":"Access changed; retry."},status=409)
    response["Cache-Control"] = "private, no-store"
    return response

@api_view(["GET","PATCH"])
@permission_classes([IsAuthenticated])
def profile(request):
    from .profile_revision_r96 import revision, decision, SYNC_FIELDS
    versioned = request.query_params.get('sync_version') == '3'
    def private(data, status=200):
        response = Response(data, status=status)
        response['Cache-Control'] = 'private, no-store'
        return response
    def snapshot(obj, state='accepted'):
        data = dict(ProfileSerializer(obj).data)
        if versioned:
            data.update(sync_version=3, state=state,
                        revision=revision(settings.SECRET_KEY, obj.user_id, obj.updated_at.isoformat(), data))
        return data
    if request.method == 'GET':
        if versioned and (not request.user.is_active or not request.user.email_verified):
            return private({'detail':'Verified active account required.'}, 403)
        obj, _ = StudentProfile.objects.get_or_create(user=request.user)
        return private(snapshot(obj))
    if not hasattr(request.data, 'get'):
        return private({'detail':'Invalid profile request.'}, 400)
    with transaction.atomic():
        user = StudentUser.objects.select_for_update().filter(pk=request.user.pk, is_active=True).first()
        if user is None or (versioned and not user.email_verified):
            return private({'detail':'Verified active account required.'}, 403)
        obj, _ = StudentProfile.objects.select_for_update().get_or_create(user=user)
        current = snapshot(obj)
        incoming = request.data
        if versioned:
            if set(incoming) != set(SYNC_FIELDS) | {'base_revision'}:
                return private({'detail':'Invalid versioned profile fields.'}, 400)
            incoming = {k:incoming[k] for k in SYNC_FIELDS}
        serializer = ProfileSerializer(obj, data=incoming, partial=True)
        serializer.is_valid(raise_exception=True)
        desired = dict(serializer.validated_data)
        if versioned:
            state = decision(current, desired, current['revision'], request.data.get('base_revision'))
            if state == 'conflict':
                return private(snapshot(obj, 'conflict'))
        if not versioned and obj.managed_r96 and any(k in SYNC_FIELDS and current[k] != v for k,v in desired.items()):
            return private({'detail':'Update Campus Walk to resolve profile changes.'},409)
        if any(current[k] != v for k,v in desired.items()):
            serializer.save(**({'managed_r96':True} if versioned else {}))
        elif versioned and not obj.managed_r96 and request.data.get('base_revision') == current['revision']:
            obj.managed_r96=True
            obj.save(update_fields=['managed_r96'])
        return private(snapshot(obj))

@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([ResendThrottle, RecoveryAccountThrottle])
@auth_payload
def request_password_reset(request):
    send_reset_if_active(request, email_value(request.data.get('email')))
    return Response({"message":"If the account exists, we will attempt to send a reset link. Check your inbox or retry later."})


def send_reset_if_active(request, email):
    if not email:
        return
    user = StudentUser.objects.filter(email__iexact=email, is_active=True).first()
    if user:
        try:
            _send_token(user, "reset-password", request)
        except Exception:
            # Never reveal existence or leak the token/email in a log.
            import logging
            logging.getLogger(__name__).warning('Password reset delivery unavailable')

@transaction.atomic
def _apply_password_reset(user_id, token, password):
    """Revalidate under the account lock shared with deletion and device recovery."""
    from django.contrib.auth.password_validation import validate_password
    user = StudentUser.objects.select_for_update().filter(pk=user_id).first()
    if not user or not user.is_active or not token_value(token) or not default_token_generator.check_token(user, token):
        raise ValueError("Invalid or expired reset link.")
    if not password_value(password):
        raise ValueError("Invalid password.")
    validate_password(password, user)
    if user.check_password(password):
        raise DjangoValidationError("Choose a different password.")
    user.set_password(password)
    user.save(update_fields=["password"])


@never_cache
@csrf_protect
@require_http_methods(["GET","POST"])
def password_reset_page(request):
    """Small first-party reset form usable on phones, without Flutter Web."""
    from .auth_throttles import browser_admit, AuthLinkReadThrottle
    _, wait = browser_admit(request, AuthLinkReadThrottle if request.method == "GET" else VerifyThrottle)
    if wait:
        response = HttpResponse("Too many attempts. Please retry later.",status=429)
        response["Retry-After"] = str(wait)
        response["Referrer-Policy"] = "no-referrer"
        return response
    uid = request.GET.get("uid", "") if request.method == "GET" else request.POST.get("uid", "")
    token = request.GET.get("token", "") if request.method == "GET" else request.POST.get("token", "")
    user = _get_user(uid) if token_value(token) else None
    valid = bool(user and user.is_active and default_token_generator.check_token(user, token))
    context = {"uid": uid, "token": token, "valid": valid, "done": False, "error": ""}
    if request.method == "POST" and valid:
        password = request.POST.get("password", "")
        confirm = request.POST.get("confirm", "")
        if password != confirm:
            context["error"] = "Passwords do not match."
        else:
            try:
                _apply_password_reset(user.pk, token, password)
            except DjangoValidationError as exc:
                context["error"] = " ".join(exc.messages)
            except ValueError:
                context.update(valid=False, error="Invalid or expired reset link.", uid="", token="")
            else:
                context["done"] = True
                context["valid"] = False
                context["uid"] = ""
                context["token"] = ""
    response = render(request, "accounts/reset_password.html", context)
    response["Referrer-Policy"] = "no-referrer"
    response["Cache-Control"] = "no-store"
    return response


@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([VerifyThrottle])
@auth_payload
def confirm_password_reset(request):
    user = _get_user(request.data.get("uid", ""))
    token = request.data.get("token", "")
    password = request.data.get("password", "")
    if not user:
        return Response({"detail":"Invalid or expired reset link."}, status=400)
    try:
        _apply_password_reset(user.pk, token, password)
    except (DjangoValidationError, TypeError, ValueError) as exc:
        return Response({"detail":str(exc)}, status=400)
    return Response({"message":"Password updated."})

@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([ResendThrottle, ResendAccountThrottle])
@auth_payload
def resend_verification(request):
    email = email_value(request.data.get("email"))
    user = StudentUser.objects.filter(email__iexact=email, email_verified=False, is_active=True).first()
    if user:
        code = issue(user)
        if code is not None:
            try:
                send_code(user.email, code)
            except Exception:
                import logging
                logging.getLogger(__name__).warning("Verification resend delivery unavailable")
    return Response({"message":"If verification is pending, we will attempt to send a code. Please wait 60 seconds before resending."})


@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([VerifyThrottle, VerificationAccountThrottle])
@auth_payload
def verify_code(request):
    email = email_value(request.data.get("email"))
    raw = request.data.get("code")
    code = raw.strip() if isinstance(raw, str) else ""
    if not verification_code_value(code):
        return Response({"detail":"Enter a valid six-digit code."},status=400)
    user = StudentUser.objects.filter(email__iexact=email, is_active=True).first()
    user = activate_code(user, code) if user else None
    if not user:
        return Response({"detail":"Incorrect or expired code. Request a new code if needed."},status=400)
    from .trial_activation055e import verification_message
    return Response({"message":verification_message(user)})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def my_invitation(request):
    """One lightweight authenticated read; no student identity is revealed."""
    invite = ensure_code(request.user)
    return Response({
        "code": invite.code,
        "invitation_count": StudentReferralAttribution.objects.filter(referrer=request.user).count(),
        "cash_reward_ngn": 0,
        "link": request.build_absolute_uri('/invite/' + invite.code + '/'),
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@auth_payload
def change_password(request):
    return change_password_data(request)

def change_password_data(request):
    """A valid current password is mandatory, even for an already logged-in user."""
    current = request.data.get('current_password')
    new = request.data.get('new_password')
    if not password_value(current) or not password_value(new):
        return Response({"detail": "Enter your current password and a valid new password."}, status=400)
    from types import SimpleNamespace
    adapter=SimpleNamespace(data={'email':request.user.email},META=request.META)
    reserve_password_attempt(adapter)
    from django.contrib.auth.password_validation import validate_password
    with transaction.atomic():
        user=StudentUser.objects.select_for_update().filter(pk=request.user.pk,is_active=True,email_verified=True).first()
        if not user or user.password!=request.user.password or not user.check_password(current):
            return Response({"detail": "Your current password is incorrect."}, status=400)
        password_verified(adapter)
        try:
            validate_password(new,user)
        except DjangoValidationError as exc:
            return Response({"detail": " ".join(exc.messages)}, status=400)
        if current == new:
            return Response({"detail": "Please choose a different password."}, status=400)
        user.set_password(new)
        user.save(update_fields=['password'])
    return Response({"message": "Password changed. Please sign in again with your new password."})
