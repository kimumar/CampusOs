"""UAD01 prospective quotes. No new institution directory or placement engine.
The R166 tariff revision is immutable; future owner versions must be additive.
"""
POLICY = 'UAD01-R166-v1'
BASE_KOBO = 700000
EXTRA_KOBO = 200000
DAYS = 5
MAX_TARGETS = 1000
KINDS = frozenset(('campus_business', 'event'))


def canonical_ids(values):
    if not isinstance(values, (tuple, list)) or not 1 <= len(values) <= MAX_TARGETS:
        raise ValueError('Select one or more canonical universities')
    if any(type(v) is not int or not 1 <= v <= 2**63-1 for v in values):
        raise ValueError('Invalid canonical university identifier')
    return sorted(set(values))


def quote(targets, known_ids, *, revision=0, config=None):
    ids = canonical_ids(targets)
    if not set(ids).issubset(set(known_ids)):
        raise ValueError('Unknown university')
    from .university_ad_config_rules_r176 import DEFAULT,validate,amount
    p=validate(DEFAULT if config is None else config)
    if type(revision) is not int or revision<0 or (revision==0 and p!=DEFAULT):raise ValueError('Invalid quote revision')
    extra = len(ids)-1
    result={'policy_revision': POLICY if revision==0 else 'UAD01-R176:'+str(revision), 'university_ids': ids, 'university_count': len(ids),
            'base_kobo': p['base_kobo'], 'additional_unit_kobo': p['additional_unit_kobo'],
            'additional_kobo': p['additional_unit_kobo']*extra, 'amount_kobo': amount(p,len(ids)),
            'days': p['days'], 'placement_fee_kobo': 0, 'auto_renewal': False}
    if revision:result['commission_terms']={k:p[k] for k in ('initial_kobo','renewal_bps','renewal_limit')}
    return result


def validate_snapshot(data):
    """Validate frozen quote, not current price or a mutable client selection."""
    q = data.get('university_ad_quote')
    if q is None:
        return None  # legacy contracts retain their original commercial policy
    if not isinstance(q, dict) or data.get('terms', {}).get('kind') not in KINDS:
        raise ValueError('Invalid university advertisement product')
    ids = canonical_ids(q.get('university_ids'))
    if any(type(q.get(k)) is not int for k in ('university_count','base_kobo','additional_unit_kobo','additional_kobo','amount_kobo','days','placement_fee_kobo')) or q.get('auto_renewal') is not False:
        raise ValueError('Invalid frozen quote types')
    revision=0;config=None
    if q.get('policy_revision')!=POLICY:
        raw=q.get('policy_revision')
        if not isinstance(raw,str) or not raw.startswith('UAD01-R176:') or not raw[11:].isascii() or not raw[11:].isdigit():raise ValueError('Invalid quote policy revision')
        revision=int(raw[11:])
        if revision<=0:raise ValueError('Invalid quote policy revision')
        from .university_ad_config_r176 import at_revision
        config=at_revision(revision)
    if q != quote(ids, ids,revision=revision,config=config) or data.get('university') != ids[0] or data.get('university_ids') != ids:
        raise ValueError('University advertisement quote snapshot conflict')
    if data['terms'].get('amount_kobo') != q['amount_kobo'] or data['terms'].get('days') != q['days']:
        raise ValueError('Campaign terms conflict with frozen quote')
    return q


def quote_for_submission(targets, expected_revision=None):
    from cwic.models import University
    from cwic.canonical_registry_r177 import canonical
    ids = canonical_ids([canonical(v) for v in canonical_ids(targets)])
    from .university_ad_config_r176 import current
    revision,config=current()
    if (revision and expected_revision is None) or (expected_revision is not None and (type(expected_revision) is not int or expected_revision!=revision)):raise ValueError('University advertisement price changed; review current terms')
    return quote(ids, University.objects.filter(pk__in=ids).values_list('pk', flat=True),revision=revision,config=config)


def require_sellable(data):
    """Require actual existing canonical targets; no free-text or membership substitute.
    Operational launch remains controlled by the existing commercial release gates.
    """
    q=validate_snapshot(data)
    if q is not None:
        from cwic.models import University
        from .models import StudentProfile
        ids=q['university_ids']
        if set(University.objects.filter(pk__in=ids).values_list('pk',flat=True))!=set(ids):
            raise ValueError('Canonical university unavailable')
        # Probe the migrated preference column, even if no students have selected yet.
        list(StudentProfile.objects.values_list('selected_university_id',flat=True)[:1])


def validate_invoice(data, invoice):
    q=validate_snapshot(data)
    if q is not None and (invoice.get('university_ad_quote')!=q or invoice.get('total_kobo')!=q['amount_kobo']):
        raise ValueError('Invoice conflicts with original university ad quote')
    if q is None and invoice.get('university_ad_quote') is not None:
        raise ValueError('Missing original university ad quote')
    return q


def matches(selected, targets):
    ids=canonical_ids(targets)
    return type(selected) is int and selected in ids
