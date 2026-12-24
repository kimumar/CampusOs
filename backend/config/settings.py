import os
from pathlib import Path
from datetime import timedelta
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent
# Private bounded creative storage, never mounted under public MEDIA_ROOT.
CW_AD_PRIVATE_ROOT = Path(os.environ.get("CW_STATE_DIR", str(BASE_DIR / ".cw-state"))) / "private-listing-creatives"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "unsafe-development-key-not-for-deployment")
DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
if not DEBUG and SECRET_KEY == "unsafe-development-key-not-for-deployment":
    raise RuntimeError("Set DJANGO_SECRET_KEY before running outside development.")
ALLOWED_HOSTS = [x.strip() for x in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if x.strip()]
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
    "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "corsheaders", "accounts", "campus_pulse", "campus_gigs",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "accounts.listing_upload_r163.ListingUploadMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "DIRS": [BASE_DIR / "templates056"], "APP_DIRS": True, "OPTIONS": {"context_processors": ["django.template.context_processors.debug", "django.template.context_processors.request", "django.contrib.auth.context_processors.auth", "django.contrib.messages.context_processors.messages"]}}]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
DATABASES = {"default": dj_database_url.config(
    default=os.environ.get("DATABASE_URL", f"sqlite:///{BASE_DIR / 'local_dev.sqlite3'}"),
    conn_max_age=60, conn_health_checks=True, ssl_require=not DEBUG and bool(os.environ.get("DATABASE_URL")),
)}
AUTH_USER_MODEL = "accounts.StudentUser"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME":"accounts.password_rules.CampusPasswordValidator"},
    {"NAME":"django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME":"django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS":{"min_length":10}},
    {"NAME":"django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME":"django.contrib.auth.password_validation.NumericPasswordValidator"},
]
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["accounts.authentication056.VerifiedJWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle","rest_framework.throttling.UserRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"anon":"20/hour","user":"200/hour", "support":"5/hour", "login_ip":"600/hour", "login_account":"10/hour", "register":"240/hour", "verify":"600/hour", "resend":"240/hour", "auth_challenge":"1200/hour", "auth_refresh":"1200/hour", "auth_refresh_credential":"12/hour", "auth_oauth":"300/hour", "auth_recovery":"60/hour", "auth_recovery_account":"10/hour", "auth_device_security":"120/hour", "auth_integrity":"600/hour", "auth_session_status":"180/hour"},
}
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "AUTH_HEADER_TYPES": ("Bearer",),
    # Re-authenticate once after upgrading pre-056.01 tokens without a password marker.
    "CHECK_REVOKE_TOKEN": True,
}
CORS_ALLOWED_ORIGINS = [x.strip() for x in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",") if x.strip()]
# Native Flutter does not require CORS. Browser development must list its origins.
# Legacy wildcard development is an explicit opt-in, never a production option.
CORS_ALLOW_ALL_ORIGINS = DEBUG and os.environ.get("CW_DEV_ALLOW_ALL_CORS", "0") == "1"
if DEBUG and os.environ.get("CW_DEV_ALLOW_ALL_HOSTS", "0") == "1" and os.environ.get("CW_LOCAL_EXPLICIT_HOSTS", "0") != "1":
    ALLOWED_HOSTS = list(set(ALLOWED_HOSTS + ["*"]))
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "Campus Walk <noreply@example.invalid>")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "1") == "1"
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:61653").rstrip("/")
PASSWORD_RESET_PUBLIC_BASE_URL = os.environ.get("PASSWORD_RESET_PUBLIC_BASE_URL", "").rstrip("/")
USE_TZ = True
TIME_ZONE = "UTC"
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
CAMPUSOS_PULSE_SUBSCRIPTION_CHECK = "accounts.pulse_access.is_eligible"
CAMPUSOS_PULSE_SUBSCRIBERS_QUERYSET = "accounts.pulse_access.eligible_users"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
# Enable only behind a verified HTTPS deployment. Local development is unchanged.
if os.environ.get("CAMPUS_WALK_PRODUCTION_SECURITY", "0") == "1":
    from django.core.exceptions import ImproperlyConfigured
    if DEBUG or len(SECRET_KEY) < 50 or SECRET_KEY.startswith("django-insecure") or len(set(SECRET_KEY)) < 5 or SECRET_KEY == "unsafe-development-key-not-for-deployment":
        raise ImproperlyConfigured("Production requires DEBUG off and a strong environment secret.")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get("CAMPUS_WALK_HSTS_SECONDS", "0"))


# Production safety: set SECURE_HSTS_SECONDS only after HTTPS/proxy validation.
if not DEBUG and os.environ.get('CAMPUS_WALK_PRODUCTION_SECURITY','0') != '1':
    # Legacy settings cannot override explicitly enabled production security.
    SECURE_SSL_REDIRECT = os.environ.get('DJANGO_SECURE_SSL_REDIRECT', '0') == '1'
    SECURE_HSTS_SECONDS = int(os.environ.get('DJANGO_HSTS_SECONDS', '0'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = os.environ.get('DJANGO_HSTS_SUBDOMAINS', '0') == '1'
    SECURE_HSTS_PRELOAD = False
PAYSTACK_SECRET_KEY = os.environ.get('PAYSTACK_SECRET_KEY','')
CAMPUS_WALK_PUBLIC_URL = os.environ.get('CAMPUS_WALK_PUBLIC_URL','').rstrip('/')

# CWIC model registration is a shared backend dependency: Growth analytics and
# Campus Gigs publisher intelligence import CWIC model classes even when the
# optional CWIC API rollout is disabled. Register the app unconditionally so
# Django assigns the correct app_label and discovers its migrations. This does
# NOT enable CWIC routes, trust endpoints, strict integrity, or any feature flag.
INSTALLED_APPS += ['cwic.apps.CwicConfig']
CWIC_CANDIDATE_ENABLED = os.environ.get('CWIC_CANDIDATE_ENABLED', '0') == '1'
# Independently enable the paid opportunity surface; never activates Trust.
CW_OPPORTUNITIES_ENABLED = os.environ.get('CW_OPPORTUNITIES_ENABLED', '1') == '1'

# Enable only after upgraded APK distribution; legacy recovery reads remain available.
CW_MANUAL_BACKUP_ONLY = os.environ.get('CW_MANUAL_BACKUP_ONLY','0') == '1'

# Trusted sessions are opt-in until mobile configuration and native validation.
CW_TRUST_ENABLED = CWIC_CANDIDATE_ENABLED and os.environ.get('CW_TRUST_ENABLED','0')=='1'
CW_TRUST_REQUIRED = os.environ.get('CW_TRUST_REQUIRED','0')=='1'
if CW_TRUST_REQUIRED and not CW_TRUST_ENABLED:
    raise RuntimeError('Strict trust requires CWIC and trusted device endpoints')
if CW_TRUST_ENABLED:
    REST_FRAMEWORK['DEFAULT_AUTHENTICATION_CLASSES']=['cwic.session_auth052.SessionAuthentication']

# Enable only after every supported mobile client sends request proof.
CW_REQUEST_PROOF_REQUIRED = os.environ.get("CW_REQUEST_PROOF_REQUIRED", "0") == "1"

if CW_REQUEST_PROOF_REQUIRED and not CW_TRUST_REQUIRED:
    raise RuntimeError('Strict request proof requires strict trusted sessions')

# Trust 055D: explicit rollout; fail closed when strict settings conflict.
CW_INTEGRITY_ENABLED = CW_TRUST_ENABLED and os.environ.get('CW_INTEGRITY_ENABLED','0')=='1'
CW_INTEGRITY_REQUIRED = os.environ.get('CW_INTEGRITY_REQUIRED','0')=='1'
CW_OWNER_MFA_REQUIRED = os.environ.get('CW_OWNER_MFA_REQUIRED','0')=='1'
if CW_INTEGRITY_REQUIRED and not (CW_INTEGRITY_ENABLED and CW_REQUEST_PROOF_REQUIRED):
    raise RuntimeError('Strict integrity requires trust and signed requests')
if CW_OWNER_MFA_REQUIRED:
    from cryptography.fernet import Fernet
    if not CW_TRUST_ENABLED:raise RuntimeError('Owner MFA requires trusted session authentication')
    Fernet(os.environ.get('CW_OWNER_MFA_KEY','').encode())
    MIDDLEWARE.insert(MIDDLEWARE.index('django.contrib.auth.middleware.AuthenticationMiddleware')+1,'cwic.owner_mfa055d.OwnerMFAMiddleware')

if CW_TRUST_ENABLED:
    from cwic.keyring055e import keyring
    if CW_TRUST_REQUIRED and keyring(os.environ) is None:
        raise RuntimeError('Strict trust requires a configured entitlement signing key')

CW_ANDROID_KEY_ATTESTATION = CW_TRUST_ENABLED and os.environ.get('CW_ANDROID_KEY_ATTESTATION','0')=='1'
CW_ANDROID_HARDWARE_REQUIRED = os.environ.get('CW_ANDROID_HARDWARE_REQUIRED','0')=='1'
if CW_ANDROID_HARDWARE_REQUIRED and not (CW_ANDROID_KEY_ATTESTATION and CW_INTEGRITY_REQUIRED):
    raise RuntimeError('Hardware requirement needs Android attestation and strict integrity')

CW_TRIAL_IDENTITY_ENABLED = CW_TRUST_ENABLED and os.environ.get('CW_TRIAL_IDENTITY_ENABLED','0')=='1'
if CW_TRIAL_IDENTITY_ENABLED:
    from cwic.trial_rules055e import trial_keys
    trial_keys(os.environ)

from cwic.distribution055f import validate_profile
CW_TRUST_DISTRIBUTION = validate_profile(os.environ.get('CW_TRUST_DISTRIBUTION','store'),strict=CW_TRUST_REQUIRED,proof=CW_REQUEST_PROOF_REQUIRED,integrity=CW_INTEGRITY_REQUIRED,hardware=CW_ANDROID_HARDWARE_REQUIRED)

MIDDLEWARE.insert(0,'cwic.trust_logs055g.TrustNoStoreMiddleware')
# Protect callback parameters in supported Django and Gunicorn application log handlers.
# Upstream proxy and external logging must also omit query strings.
LOGGING={
 'version':1,'disable_existing_loggers':False,
 'filters':{'cw_callback_redaction':{'()':'cwic.trust_logs055g.CallbackRedaction'},'cw_safe_operational':{'()':'accounts.reliability_m19.SafeOperationalLog'}},
 'handlers':{'cw_safe_console':{'class':'logging.StreamHandler','filters':['cw_callback_redaction','cw_safe_operational']}},
 'loggers':{name:{'handlers':['cw_safe_console'],'level':'INFO','propagate':False} for name in ('django.server','django.request','gunicorn.access','gunicorn.error','cwic','accounts')},
}


# Subscription source is available without enabling strict enforcement during development.
CW_SUBSCRIPTION_STRICT = os.environ.get('CW_SUBSCRIPTION_STRICT','0') == '1'
if CW_SUBSCRIPTION_STRICT and not (CW_TRUST_REQUIRED and CW_REQUEST_PROOF_REQUIRED and CW_TRIAL_IDENTITY_ENABLED):
    raise RuntimeError('Strict subscriptions require trusted sessions, signed request proof and persistent trial identity')
# Commission only after owner-approved provider migration; legacy rights remain unchanged.
CW_SUBSCRIPTION_PROVIDER_ONLY = os.environ.get('CW_SUBSCRIPTION_PROVIDER_ONLY','0') == '1'
CW_SUBSCRIPTION_EXTERNAL_CHECKOUT = os.environ.get('CW_SUBSCRIPTION_EXTERNAL_CHECKOUT','0') == '1'
# M17: opt-in host-agent fencing. Enable only after the independent host agent is registered on every worker host.
CW_M17_HOST_FENCING_REQUIRED = os.environ.get('CW_M17_HOST_FENCING_REQUIRED','0') == '1'

# Optional local image-receipt OCR; no remote processing.
CW_RECEIPT_TESSERACT = os.environ.get('CW_RECEIPT_TESSERACT','')
CW_RECEIPT_PDFTOTEXT = os.environ.get('CW_RECEIPT_PDFTOTEXT','')

# M01 unified commerce: isolated provider sandbox only; no implicit live activation.
CW_COMMERCE_SANDBOX = os.environ.get('CW_COMMERCE_SANDBOX','0') == '1'
CW_COMMERCE_SANDBOX_ACCOUNT = os.environ.get('CW_COMMERCE_SANDBOX_ACCOUNT','')
# Sandbox-only, independently switched, never use production credentials.
CW_OPAY_SANDBOX_ENABLED = os.environ.get('CW_OPAY_SANDBOX_ENABLED','0') == '1'
CW_OPAY_SANDBOX_MERCHANT_ID = os.environ.get('CW_OPAY_SANDBOX_MERCHANT_ID','')
CW_OPAY_SANDBOX_SECRET = os.environ.get('CW_OPAY_SANDBOX_SECRET','')
CW_OPAY_SANDBOX_CALLBACK = os.environ.get('CW_OPAY_SANDBOX_CALLBACK','')
# Production cannot activate in R286: the direct merchant contract source gate is false.
CW_OPAY_LIVE_ENABLED = os.environ.get('CW_OPAY_LIVE_ENABLED','0') == '1'
CW_OPAY_LIVE_MERCHANT_ID = os.environ.get('CW_OPAY_LIVE_MERCHANT_ID','')
CW_OPAY_LIVE_SECRET = os.environ.get('CW_OPAY_LIVE_SECRET','')
CW_OPAY_LIVE_CALLBACK = os.environ.get('CW_OPAY_LIVE_CALLBACK','')
CW_PAYSTACK_MONTHLY_TEST_PLAN = os.environ.get('CW_PAYSTACK_MONTHLY_TEST_PLAN','')
CW_GOOGLE_BILLING_SANDBOX = os.environ.get('CW_GOOGLE_BILLING_SANDBOX','0') == '1'
# Referrer eligibility decision remains outstanding; explicit owner choice required.
CW_STUDENT_CASH_REFERRALS = os.environ.get('CW_STUDENT_CASH_REFERRALS','disabled')

# Explicit activation only after production acceptance and eligibility approval.
CW_M13_PERSONAL_POLICY_ENABLED = os.environ.get("CW_M13_PERSONAL_POLICY_ENABLED","0") == "1"
# M14 reward accrual/reversal workers remain off until native financial acceptance.
CW_M14_FINANCIAL_CORE_ENABLED = os.environ.get("CW_M14_FINANCIAL_CORE_ENABLED","0") == "1"
CW_COMMERCIAL_PAYSTACK_CHECKOUT_ENABLED = os.environ.get("CW_COMMERCIAL_PAYSTACK_CHECKOUT_ENABLED","0") == "1"
CW_M15_COMMERCIAL_POSTING_ENABLED = os.environ.get("CW_M15_COMMERCIAL_POSTING_ENABLED","0") == "1"
# Do not activate Group D until exact release, financial and privacy acceptance.
CW_GROUP_D_RELEASE_ACCEPTED = os.environ.get("CW_GROUP_D_RELEASE_ACCEPTED","0") == "1"
CW_GROUP_D_PAID_PLACEMENTS_ENABLED = os.environ.get("CW_GROUP_D_PAID_PLACEMENTS_ENABLED","0") == "1"
CW_GROUP_D_CHALLENGES_ENABLED = os.environ.get("CW_GROUP_D_CHALLENGES_ENABLED","0") == "1"
CW_M10_PROVIDER_WRITES_ENABLED = os.environ.get("CW_M10_PROVIDER_WRITES_ENABLED","0") == "1"
CW_M15_PROMOTIONS_ENABLED = os.environ.get("CW_M15_PROMOTIONS_ENABLED","0") == "1"
CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED = os.environ.get("CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED","0") == "1"
CW_GOOGLE_REGIONS_VERSION = os.environ.get("CW_GOOGLE_REGIONS_VERSION","").strip()
CW_STUDENT_WITHDRAWALS_ENABLED = os.environ.get("CW_STUDENT_WITHDRAWALS_ENABLED","0") == "1"

# Dedicated stable secret; do not rotate until open payouts have been reconciled.
CW_PAYOUT_DESTINATION_KEY = os.environ.get("CW_PAYOUT_DESTINATION_KEY", "")

# Google authenticated Pub/Sub sandbox notifications, disabled by default.
CW_GOOGLE_RTDN_SANDBOX = os.environ.get('CW_GOOGLE_RTDN_SANDBOX','0') == '1'
CW_GOOGLE_RTDN_AUDIENCE = os.environ.get('CW_GOOGLE_RTDN_AUDIENCE','')
CW_GOOGLE_RTDN_SERVICE_EMAIL = os.environ.get('CW_GOOGLE_RTDN_SERVICE_EMAIL','')
CW_GOOGLE_RTDN_SUBSCRIPTION = os.environ.get('CW_GOOGLE_RTDN_SUBSCRIPTION','')

# Dedicated Fernet key, external to the package; sandbox notification inbox only.
CW_GOOGLE_RTDN_ENCRYPTION_KEY = os.environ.get('CW_GOOGLE_RTDN_ENCRYPTION_KEY','')

# Live new purchases and recurring remain disabled until independently accepted.
CW_PAYSTACK_LIVE_CHECKOUT = os.environ.get("CW_PAYSTACK_LIVE_CHECKOUT","0") == "1"
CW_PAYSTACK_LIVE_RENEWALS = os.environ.get('CW_PAYSTACK_LIVE_RENEWALS','0') == '1'
CW_PAYSTACK_MONTHLY_LIVE_PLAN = os.environ.get('CW_PAYSTACK_MONTHLY_LIVE_PLAN','')

CW_GOOGLE_BILLING_LIVE = os.environ.get('CW_GOOGLE_BILLING_LIVE','0') == '1'
from accounts.platform_checkout_rules_m25c import validate_play_purchase_mode
CW_GOOGLE_PLAY_PURCHASE_MODE = validate_play_purchase_mode(os.environ.get('CW_GOOGLE_PLAY_PURCHASE_MODE','billing').strip().lower())
CW_GOOGLE_RTDN_LIVE = os.environ.get('CW_GOOGLE_RTDN_LIVE','0') == '1'

# Additional owner-reviewed M01 operations; default OFF.
CW_GOOGLE_PROMOTIONS_ENABLED = os.environ.get("CW_GOOGLE_PROMOTIONS_ENABLED","0") == "1"
# M25B Free promotional inference is a narrow, deployment-owner-controlled lane.
# It remains OFF until verified spare capacity and explicit owner approval.
CW_FREE_PROMO_INFERENCE_ENABLED = os.environ.get("CW_FREE_PROMO_INFERENCE_ENABLED","0") == "1"
CW_GOOGLE_SETTLEMENT_ENABLED = os.environ.get("CW_GOOGLE_SETTLEMENT_ENABLED","0") == "1"
CW_PAYOUT_BANK_RESOLVE_ENABLED = os.environ.get("CW_PAYOUT_BANK_RESOLVE_ENABLED","0") == "1"

# Explicit opt-in after sponsorship legal/financial and runtime acceptance.
CW_SPONSORSHIP_ENABLED = os.environ.get("CW_SPONSORSHIP_ENABLED","0") == "1"

MIDDLEWARE.append("accounts.remote_m11_r12.RemoteControlsMiddleware")

from corsheaders.defaults import default_headers as _cors_default_headers
CORS_ALLOW_HEADERS = tuple(dict.fromkeys((*globals().get("CORS_ALLOW_HEADERS", _cors_default_headers), "x-campus-build", "idempotency-key")))

# R14: no paid telemetry, external transport, or mandatory update activation.
CW_M19_VERIFIED_UPDATE_BUILD = int(os.environ.get('CW_M19_VERIFIED_UPDATE_BUILD','0'))
CW_M15_SPONSOR_INSTALLMENTS_ENABLED = os.environ.get('CW_M15_SPONSOR_INSTALLMENTS_ENABLED','0') == '1'
MIDDLEWARE.insert(0,'accounts.reliability_m19.MetricsMiddleware')
# M19 has no approved new recurring external expense. No SDK or paid transport.
from accounts.reliability_rules_m19 import budget_allows as _m19_budget_allows
CW_M19_EXTERNAL_MONTHLY_COST_KOBO = int(os.environ.get('CW_M19_EXTERNAL_MONTHLY_COST_KOBO','0'))
if not _m19_budget_allows(CW_M19_EXTERNAL_MONTHLY_COST_KOBO):
    raise RuntimeError('M19 external expenditure is not approved')

MIDDLEWARE.append('accounts.policy_invalidation_m09_r33.BrowserPolicyRevisionMiddleware')

# Optional private Play Console earnings export. ADC needs read-only object access.
CW_GOOGLE_EARNINGS_BUCKET = os.environ.get("CW_GOOGLE_EARNINGS_BUCKET", "").strip()
CW_GOOGLE_EARNINGS_OWNER_ID = os.environ.get("CW_GOOGLE_EARNINGS_OWNER_ID", "").strip()

# Group E paid recruitment requires explicit release acceptance and owner category switch.
CW_EMPLOYER_RECRUITMENT_ENABLED = os.environ.get("CW_EMPLOYER_RECRUITMENT_ENABLED", "0") == "1"
CW_GROUP_E_RELEASE_ACCEPTED = os.environ.get("CW_GROUP_E_RELEASE_ACCEPTED", "0") == "1"

# Group F exact evidence required in addition to the existing deployment/category switches.
CW_GROUP_F_RELEASE_ACCEPTED = os.environ.get("CW_GROUP_F_RELEASE_ACCEPTED", "0") == "1"
CW_GROUP_F_RECEIPT_PATH = os.environ.get("CW_GROUP_F_RECEIPT_PATH", "")
CW_GROUP_F_RECEIPT_SHA256 = os.environ.get("CW_GROUP_F_RECEIPT_SHA256", "")
CW_GROUP_F_MANIFEST_PATH = os.environ.get("CW_GROUP_F_MANIFEST_PATH", "")
