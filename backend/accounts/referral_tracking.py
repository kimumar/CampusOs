"""Public partner referral redirect and privacy-conservative traffic accounting."""
import hashlib
import secrets
from urllib.parse import urlencode
from django.conf import settings
from django.http import Http404
from django.shortcuts import redirect
from django.views.decorators.http import require_GET
from .models import ReferralPartner, PartnerReferralCode, ReferralLinkVisit


@require_GET
def referral_redirect(request, code):
    normalized = code.strip().upper()
    partner = ReferralPartner.objects.filter(code=normalized, active=True).first()
    if not partner:
        alias = PartnerReferralCode.objects.select_related("partner").filter(
            code=normalized, active=True, partner__active=True).first()
        partner = alias.partner if alias else None
    if partner is None:
        raise Http404("Referral code is not active")
    # Avoid arbitrary redirect targets. FRONTEND_URL must be owned by Campus Walk.
    destination = "/join/?" + urlencode({"ref": normalized})
    existing = request.COOKIES.get("cw_visitor", "")
    if len(existing) > 96 or len(existing) < 20 or not existing.isascii():
        existing = ""
    token = existing or secrets.token_urlsafe(32)
    visitor_hash = hashlib.sha256((settings.SECRET_KEY + ":" + token).encode()).hexdigest()
    ReferralLinkVisit.objects.get_or_create(partner=partner, visitor_hash=visitor_hash,
                                           defaults={"code_used": normalized})
    response = redirect(destination)
    response.set_cookie("cw_visitor", token, max_age=60 * 60 * 24 * 30,
                        httponly=True, secure=not settings.DEBUG, samesite="Lax")
    # This cookie is a fallback only. Website registration must explicitly submit ref.
    if not request.COOKIES.get("cw_first_partner"):
        response.set_cookie("cw_first_partner", partner.code, max_age=60 * 60 * 24 * 30,
                            httponly=True, secure=not settings.DEBUG, samesite="Lax")
    response["Cache-Control"] = "no-store"
    return response
