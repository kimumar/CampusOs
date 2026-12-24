"""Pre-approved static Campus Walk Plus copy for later M29C rendering.

Content-only catalogue. It intentionally has no model, personalization, remote
asset, database, storage, worker, advertiser-impression or commission dependency.
Placement eligibility, paid-campaign priority and rendering remain M29C scope.
"""
from types import MappingProxyType

VERSION = 'R164-PROMO-INF01-1'
PREAPPROVED = True

PROMOTIONS = (
    MappingProxyType({
        'id': 'plus_academic_home',
        'placement': 'home',
        'headline': 'Better grades. Greater opportunities.',
        'body': 'Unlock deeper academic support, smarter study tools and more student opportunities in one place.',
        'benefits': (
            'Advanced Campus AI',
            'Smart Notes and Academic Rescue tools',
            'Academic planning and revision support',
            'Access Gigs & Opportunities',
            'An ad-free experience',
        ),
    }),
    MappingProxyType({
        'id': 'plus_study_support',
        'placement': 'academic_tools',
        'headline': 'Make every study session count.',
        'body': 'Get more support for understanding topics, organising revision and preparing for assessments.',
        'benefits': (
            'Advanced Campus AI',
            'Smart Notes and Academic Rescue tools',
            'Academic planning and revision support',
            'An ad-free experience',
        ),
    }),
    MappingProxyType({
        'id': 'plus_campus_life',
        'placement': 'campus_life',
        'headline': 'Make more of your university experience.',
        'body': 'Bring stronger academic support and useful student opportunities into your Campus Walk experience.',
        'benefits': (
            'Access Gigs & Opportunities',
            'Advanced Campus AI',
            'Smart Notes and Academic Rescue tools',
            'An ad-free experience',
        ),
    }),
)


def for_placement(placement):
    """Return one immutable, pre-approved creative for a known placement."""
    if not isinstance(placement, str) or len(placement) > 48:
        return None
    return next((item for item in PROMOTIONS if item['placement'] == placement), None)


def fallback_for_placement(placement, *, paid_campaign_available, eligible_for_internal_promotion):
    """Select static fallback only after server-side paid and entitlement checks.

    The caller supplies authoritative booleans from the existing campaign and
    entitlement services. This module never queries either service or stores
    impressions; M29C owns placement rendering and campaign integration.
    """
    if type(paid_campaign_available) is not bool or type(eligible_for_internal_promotion) is not bool:
        return None
    if paid_campaign_available or not eligible_for_internal_promotion:
        return None
    return for_placement(placement)
