"""Bounded, independent authentication lanes. Untrusted inputs never grant access.
Database conditional updates enforce shared authentication lanes across web processes.
Trusted proxy/NAT behavior still requires deployment acceptance.
"""
import hashlib
from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle


class _DurableThrottle(SimpleRateThrottle):
    def allow_request(self, request, view):
        if self.rate is None:
            return True
        key = self.get_cache_key(request, view)
        if key is None:
            return True
        from .throttle_store_r95 import reserve_sliding
        allowed, _, self.remaining = reserve_sliding(key, self.timer(), self.duration, self.num_requests)
        return allowed

    def wait(self):
        return getattr(self, 'remaining', self.duration)


class _IPThrottle(_DurableThrottle):
    def get_ident(self, request):
        # Do not trust arbitrary forwarded addresses supplied by clients.
        return request.META.get("REMOTE_ADDR") or "unknown"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LoginIPThrottle(_IPThrottle):
    scope = "login_ip"


class ChallengeThrottle(_IPThrottle):
    scope = "auth_challenge"

    def get_cache_key(self, request, view):
        # Separate login and renewal challenges. Bound the set of bucket names.
        purpose = request.data.get('purpose') if hasattr(request.data,'get') else None
        lane = purpose if isinstance(purpose, str) and purpose in {'login', 'refresh', 'oauth', 'link', 'unlink', 'rec_start', 'rec_finish', 'reauth', 'retire', 'logout', 'restore_get'} else 'invalid'
        return self.cache_format % {"scope": f"{self.scope}_{lane}", "ident": self.get_ident(request)}


class RefreshIPThrottle(_IPThrottle):
    scope = "auth_refresh"


class RefreshCredentialThrottle(_DurableThrottle):
    scope = "auth_refresh_credential"

    def get_cache_key(self, request, view):
        token = request.data.get('refresh') if hasattr(request.data,'get') else None
        if not isinstance(token, str) or not 1 <= len(token) <= 8192:
            return None  # Independent IP cap remains in effect.
        try:
            ident = hashlib.sha256(token.encode('utf-8')).hexdigest()
        except UnicodeError:
            return None  # Malformed credentials remain subject to the IP lane.
        return self.cache_format % {"scope": self.scope, "ident": ident}


class OAuthThrottle(_IPThrottle):
    scope = "auth_oauth"


class RecoveryIPThrottle(_IPThrottle):
    scope = "auth_recovery"


class DeviceSecurityThrottle(_IPThrottle):
    scope = "auth_device_security"


class IntegrityThrottle(_IPThrottle):
    scope = "auth_integrity"


class SessionStatusThrottle(_DurableThrottle):
    scope = "auth_session_status"

    def get_cache_key(self, request, view):
        return UserRateThrottle.get_cache_key(self, request, view)


class RegisterThrottle(_IPThrottle):
    scope = "register"


class VerifyThrottle(_IPThrottle):
    scope = "verify"


class ResendThrottle(_IPThrottle):
    scope = "resend"


class LoginAccountThrottle(_DurableThrottle):
    scope = "login_account"

    def get_cache_key(self, request, view):
        from .auth_input_r106 import email_value
        email = email_value(request.data.get("email")) if hasattr(request.data,"get") else ""
        if not email:
            return None
        ident = hashlib.sha256(email.encode("utf-8")).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": ident}


class RecoveryAccountThrottle(LoginAccountThrottle):
    scope = "auth_recovery_account"


class PasswordAttemptThrottle(LoginAccountThrottle):
    """Reserve each in-flight password check; release only a proven correct password.

    Fixed windows prevent a rejected request extending another student's cooldown.
    All processes share the durable database counter; never store email.
    """
    def allow_request(self, request, view):
        if self.rate is None:
            return True
        account_key = self.get_cache_key(request, view)
        if account_key is None:
            return True
        from .throttle_store_r95 import reserve
        from .throttle_store_r95 import reserve_sliding
        # A single hostile network cannot spend the entire account lane. Keep
        # a wider aggregate rolling cap for distributed password abuse.
        now=self.timer()
        ip=hashlib.sha256((request.META.get('REMOTE_ADDR') or 'unknown').encode()).hexdigest()
        allowed, key, self.remaining = reserve(account_key + '_password_ip_'+ip, now, self.duration, self.num_requests)
        if allowed:
            allowed, _, self.remaining = reserve_sliding(account_key+'_password_global',now,self.duration,120)
        if allowed:
            request._cw_password_reservation = key
        return allowed


def reserve_password_attempt(request):
    from rest_framework.exceptions import Throttled
    throttle = PasswordAttemptThrottle()
    if not throttle.allow_request(request, None):
        raise Throttled(wait=throttle.wait())


def password_verified(request):
    key = getattr(request, '_cw_password_reservation', None)
    if key is not None:
        request._cw_password_reservation = None
        from .throttle_store_r95 import release
        release(key)


def browser_admit(request, *classes, email=None, password=False):
    """Share exact durable API lanes for browser and mobile; return retry seconds."""
    from types import SimpleNamespace
    from rest_framework.exceptions import APIException
    adapter = SimpleNamespace(META=request.META, data={'email': email or ''})
    try:
        for cls in classes:
            throttle = cls()
            if not throttle.allow_request(adapter, None):
                return adapter, max(1, int(throttle.wait() + 1))
        if password:
            reserve_password_attempt(adapter)
    except APIException as exc:
        return adapter, max(1, int(getattr(exc, 'wait', None) or 30))
    return adapter, 0

class VerificationAccountThrottle(LoginAccountThrottle):
    scope = 'verification_account'
    rate = '20/hour'

class ResendAccountThrottle(LoginAccountThrottle):
    scope = 'verification_resend_account'
    rate = '5/hour'


class AuthLinkReadThrottle(_IPThrottle):
    """Bound public token-link previews independently of code submission.

    Email security scanners and page reloads do not consume OTP write quota.
    """
    scope = 'auth_link_read'
    rate = '300/hour'
