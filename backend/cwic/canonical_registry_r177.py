"""Historical IDs are retained. Canonical redirects only affect self-declared targeting,
never verified academic memberships, class grants, or financial contract identities.
"""
def equivalence(value):
    from .models import University
    if value is None:return set()
    row=University.objects.filter(pk=value).values('pk','registry_metadata').first()
    if not row:return set()
    target=row['registry_metadata'].get('merged_into_r177',value)
    if type(target) is not int or target<1:return set()
    canonical=University.objects.filter(pk=target).values('registry_metadata').first()
    if not canonical or canonical['registry_metadata'].get('merged_into_r177'):raise ValueError('Invalid registry redirect')
    return {target,*University.objects.filter(registry_metadata__merged_into_r177=target).values_list('pk',flat=True)}

def canonical(value):
    from .models import University
    if value is None:return None
    row=University.objects.filter(pk=value).first()
    if row is None:raise ValueError('Unknown canonical institution')
    target=row.registry_metadata.get('merged_into_r177',value)
    if target not in equivalence(value):raise ValueError('Unknown canonical institution')
    return target

def same_selection(value,targets):
    return bool(equivalence(value).intersection(targets))
