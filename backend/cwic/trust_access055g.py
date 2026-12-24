"""Compatibility entry point for pure subscription entitlement decisions.
Runtime feature authorization uses access056.allowed, which also enforces switches.
"""
from .access056 import allowed as access
