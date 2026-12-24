"""Exact reviewed portions of one final provider case, no inferred amounts."""
from .business_rules_m09 import integer


def portion(total, previous, requested=None):
    integer(total,1)
    used=0;seen=set()
    for identity,n in previous:
        if identity in seen:raise ValueError('Duplicate provider case allocation identity')
        seen.add(identity);used+=integer(n,1,total)
    if used>total:raise ValueError('Historical provider case is overallocated')
    n=total if requested is None else integer(requested,1,total)
    if n>total-used:raise ValueError('Provider case allocation exceeds unallocated remainder')
    return n


def remaining(total, previous):
    integer(total,1);seen=set();used=0
    for identity,n in previous:
        if identity in seen:raise ValueError('Duplicate provider case allocation identity')
        seen.add(identity);used+=integer(n,1,total)
    if used>total:raise ValueError('Historical provider case is overallocated')
    return total-used
