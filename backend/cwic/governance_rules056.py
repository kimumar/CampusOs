"""Withdrawal does not establish legal fulfillment or terminate safeguarding duties."""
WITHDRAWABLE=frozenset({'data_access','data_correction','account_deletion','privacy_complaint','appeal'})

def can_withdraw(kind,status):
    return isinstance(kind,str) and kind in WITHDRAWABLE and status=='pending'


LINKABLE=frozenset({'data_access','data_correction','account_deletion','privacy_complaint','copyright','safeguarding'})

def can_link_appeal(kind,status):
    return isinstance(kind,str) and kind in LINKABLE and status=='reviewed'

def valid_appeal_reference(kind,reference):
    return reference is None or (kind=='appeal' and type(reference) is int and 0<reference<2**63)


def corrected_name(expected,replacement):
    if not isinstance(expected,str) or len(expected)>100 or not isinstance(replacement,str):raise ValueError('Invalid correction')
    new=replacement.strip()
    if len(new)>100 or any(ord(c)<32 or ord(c)==127 for c in new) or new==expected:raise ValueError('Invalid or unchanged preferred name')
    return new
