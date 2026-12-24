"""Fixed-destination incident continuation, never a user-supplied redirect URL."""
INCIDENT_PATH='/control/security/incidents/'
MFA_PATH='/control/security/mfa/'

def incident_id(raw):
    if isinstance(raw,str) and raw.isascii() and raw.isdecimal() and 1<=len(raw)<=18 and int(raw)>0:
        return str(int(raw))
    return ''

def step_up_url(raw):
    selected=incident_id(raw)
    return MFA_PATH+'?step_up=1'+('&incident='+selected if selected else '')

def resume_url(raw):
    selected=incident_id(raw)
    return INCIDENT_PATH+'?incident='+selected if selected else '/control/'
