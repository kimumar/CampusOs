"""Independent campaign publication binding; not a funding substitute."""
KINDS=frozenset(('campus_business','corporate_sponsor','feature_sponsor','event'))


def current_partner(data,partner,first_approval=None):
    """Historical campaigns require proof of approval AFTER the current partner revision.
    A suspension followed by re-approval cannot revive an old signed creative.
    """
    if not partner or partner.payload.get('state')!='approved' or partner.payload.get('identity')!=data.get('partner'):return False
    bound=data.get('partner_revision')
    if bound is not None:return type(bound) is int and bound==partner.pk
    return bool(first_approval and first_approval.payload.get('state')=='approved'
                and first_approval.payload.get('identity')==data.get('identity')
                and first_approval.payload.get('partner')==data.get('partner')
                and partner.pk<first_approval.pk)
