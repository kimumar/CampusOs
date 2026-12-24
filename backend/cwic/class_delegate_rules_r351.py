"""Pure role, cap, and consent rules for verified class-admin appointments."""
from .rep_rules_r178 import eligible_grants
PERMISSIONS=frozenset({'announcements','invitations'})

def permissions(value):
    if type(value) is not list or not value or any(type(p) is not str or p not in PERMISSIONS for p in value) or len(set(value))!=len(value):
        raise ValueError('Select supported class permissions')
    return frozenset(value)

def available_roles(reviewed,delegated,*,permission=None):
    # Owner-reviewed legacy roles retain their existing authority; delegated rows
    # must always be subordinate to the one reviewed principal.
    if permission is not None and permission not in PERMISSIONS:return []
    all_rows=[*reviewed,*(r[:3] for r in delegated)]
    valid=eligible_grants(all_rows)
    if not valid:return []
    return [r[0] for r in reviewed]+[r[0] for r in delegated if permission is None or permission in r[3]]

def reserve(reviewed,delegated,target):
    if not eligible_grants(reviewed) or sum(row[2]=='principal' for row in reviewed)!=1:
        raise PermissionError('Verified principal required')
    if any(row[1]==target for row in [*reviewed,*delegated]):
        raise ValueError('Student already has a class role or reservation')
    if len(reviewed)+len(delegated)>=3:
        raise ValueError('Both class administrator positions are reserved or active')
