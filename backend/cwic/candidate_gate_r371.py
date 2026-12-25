"""Runtime CWIC/opportunity route gate.

URLConf is mounted independently of process-start flags so override_settings
and live policy can enable or disable candidate routes without remounting.
Disabled candidate surfaces fail closed with 404.
"""
from django.conf import settings
from django.http import HttpResponseNotFound

OPPORTUNITY_PREFIXES = (
    '/api/v1/cwic/opportunities/',
)


class CwicCandidateGateMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if path.startswith('/api/v1/cwic/'):
            cwic = bool(getattr(settings, 'CWIC_CANDIDATE_ENABLED', False))
            opportunities = bool(getattr(settings, 'CW_OPPORTUNITIES_ENABLED', False))
            if not cwic:
                allowed = opportunities and any(path.startswith(prefix) or path.rstrip('/') + '/' == prefix for prefix in OPPORTUNITY_PREFIXES)
                if not allowed:
                    return HttpResponseNotFound()
        if path.startswith('/control/cwic/') or path.startswith('/control/security/') or path.startswith('/control/recovery/'):
            if not getattr(settings, 'CWIC_CANDIDATE_ENABLED', False):
                return HttpResponseNotFound()
        return self.get_response(request)
