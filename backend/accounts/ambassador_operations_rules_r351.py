"""Read-only, exact aggregate reconciliation. No acquisition payout."""
from .community_growth_rules_m48c import activity_breakdown


def acquisition_overlap(*,direct,organic,both,same_promoter,partner_conflicts):
    """Count current-institution account identities once, not reward claims."""
    fields=(direct,organic,both,same_promoter,partner_conflicts)
    if any(type(value) is not int or value<0 for value in fields):
        raise ValueError('Invalid attribution counts')
    distinct=direct+organic-both
    if both>min(direct,organic) or same_promoter>both or partner_conflicts>direct:
        raise ValueError('Inconsistent attribution counts')
    return {'direct':direct,'organic':organic,'both':both,'same_promoter':same_promoter,
            'different_promoters':both-same_promoter,'distinct_accounts':distinct,
            'direct_partner_overlap':partner_conflicts,'financial_credit':False}


def founding_status(*,invited,accepted,suspended,expired_or_ineligible,active,consented,observed):
    """Disclose known operational state, not inferred inactivity or financial eligibility."""
    if any(type(value) is not int or value<0 for value in (invited,accepted,suspended,expired_or_ineligible)):
        raise ValueError('Invalid appointment counts')
    return {'invited':invited,'accepted':accepted,'suspended':suspended,
            'expired_or_ineligible_active_records':expired_or_ineligible,
            'open_records':invited+accepted+suspended+expired_or_ineligible+active,
            'active_service_activity':activity_breakdown(active,consented,observed),
            'financial_activation':False}
