"""Pure prospective service-history rules."""

def close_boundary(start,expiry,now):
    if any(v is None or v.utcoffset() is None for v in (start,expiry,now)) or not start<expiry or now<start:
        raise ValueError('Invalid service history')
    return min(expiry,now)


def roster_change(kind,old_user,new_user,old_university,new_university,old_role,new_role):
    if kind=='transfer' and old_user==new_user and (old_university,old_role)!=(new_university,new_role):return True
    if kind=='replacement' and old_user!=new_user and (old_university,old_role)==(new_university,new_role):return True
    raise ValueError('Invalid roster change')
