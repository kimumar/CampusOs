"""Deployment-specific policies. Compatibility mode never issues offline authorization.
No automatic downgrade when Play Integrity or hardware attestation fails.
"""
def validate_profile(profile,*,strict,proof,integrity,hardware):
    if profile not in ('store','private-hardware','compat-online'):raise ValueError('Unknown Trust distribution profile')
    if profile=='private-hardware' and not (strict and proof and integrity and hardware):raise ValueError('Private hardware policy requires strict signed and hardware-attested sessions')
    if profile=='compat-online' and not (strict and proof and not integrity and not hardware):raise ValueError('Compatibility deployment requires signed online sessions, no attestation claim')
    return profile

def provider_allowed(profile,provider):
    return provider in ('play','apple') if profile=='store' else provider=='private-key' if profile=='private-hardware' else False

def offline_allowed(profile):return profile!='compat-online'
