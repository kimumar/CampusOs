from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .legal_content056 import LAST_UPDATED, PRIVACY_SECTIONS, TERMS_SECTIONS


def _page(request, title, summary, sections, key=None):
    from .remote_m11_r12 import published_document
    document=published_document(key) if key else None
    if document:
        title=document.title
        sections=[{"heading":document.title,"paragraphs":document.body.splitlines()}]
    from .legal_pricing_m09_r31 import disclosure
    current_price=disclosure(key)
    if current_price:
        sections=[{'heading':'Current subscription pricing (new purchases)',
                   'paragraphs':current_price['paragraphs']},
                  *([{'heading':'Published document and historical terms','paragraphs':[current_price['notice']]}] if document else []),*sections]
    updated=document.published_at.date().isoformat() if document else LAST_UPDATED
    response = render(request, "accounts/legal_document056.html", {
        "title": title,
        "summary": summary,
        "last_updated": updated,
        "sections": sections,
    })
    response["Cache-Control"] = "no-store"
    response["X-Content-Type-Options"] = "nosniff"
    response["X-Frame-Options"] = "DENY"
    response["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@never_cache
@require_GET
def privacy_policy(request):
    return _page(
        request,
        "Privacy Policy",
        "How Campus Walk collects, uses, protects and manages information.",
        PRIVACY_SECTIONS, key="privacy",
    )


@never_cache
@require_GET
def terms_of_service(request):
    return _page(
        request,
        "Terms of Service",
        "The rules and conditions for using Campus Walk.",
        TERMS_SECTIONS, key="terms",
    )


@never_cache
@require_GET
def account_deletion(request):
    from .legal_content056 import OPERATOR_EMAIL
    return _page(request, 'Request account deletion',
        'Campus Walk account and associated data deletion requests', [
        {'heading':'How to request deletion', 'paragraphs':[
          'In Campus Walk, open Profile, then Privacy and rights, choose Request account deletion and submit your request.',
          f'If you cannot access the app, email {OPERATOR_EMAIL} from the email address associated with your Campus Walk account. Use the subject Campus Walk account deletion. We will verify account ownership before processing your request.',
          'Do not send a password, card number, PIN or verification code. Save an encrypted backup of device-only academic records before deletion. Uninstalling the app does not submit a deletion request.']},
        {'heading':'Data handling', 'paragraphs':[
          'Requests are reviewed by the operator; submission does not immediately delete the account. We will explain which records can be deleted and which limited records must be retained for security, accounting, disputes or legal obligations. Contact support for the status and applicable retention periods.',
          'If you have an active Google Play subscription, manage or cancel renewal in Google Play before requesting deletion. Account deletion is not a guarantee of a refund.']}
    ])


@never_cache
@require_GET
def remote_legal(request,key):
    from django.http import Http404
    from .remote_m11_r12 import LEGAL_KEYS,published_document
    if key not in LEGAL_KEYS:raise Http404
    doc=published_document(key)
    if not doc:raise Http404
    return _page(request,doc.title,'Published Campus Walk legal document',[],key=key)
