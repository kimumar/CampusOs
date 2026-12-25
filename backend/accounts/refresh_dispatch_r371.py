"""Refresh dispatch that follows the current trust setting, not import-time URLConf."""
from django.conf import settings
from .refresh056 import VerifiedRefreshView


def refresh(request, *args, **kwargs):
    if getattr(settings, 'CW_TRUST_ENABLED', False):
        from cwic.trust052 import LegacyRefreshView
        return LegacyRefreshView.as_view()(request, *args, **kwargs)
    return VerifiedRefreshView.as_view()(request, *args, **kwargs)
