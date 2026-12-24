"""Separate observed exclusions from evidence gaps, without publishing any candidate."""
from collections import Counter
import re,json

EXCLUSIONS = frozenset({
    'invalid_or_unapproved_link','invalid_application_url','generic_registration','duplicate_verified',
    'geographic_exclusion','nigeria_excluded','upfront_fee','unpaid','unpaid_nonremote',
    'owner_blocked','senior_title','experience_over_two_years',
    'applicant_fee_or_payment_demand','non_nigerian_onsite_or_hybrid','beginner_explicitly_excluded',
    'not_active_vacancy','advanced_qualification_required','expired_deadline',
    'closed_application','provider_listing_unavailable','provider_listing_changed',
})
RECOVERABLE = frozenset({
    'permission_or_description_missing','pay_unconfirmed','compensation_conflict','beginner_evidence_missing',
    'work_arrangement_unproven','remote_nigeria_eligibility_unproven',
    'work_authorization_uncertain','restricted_geography_requires_review',
    'invalid_deadline','work_arrangement_conflict','source_indexing_permission_pending','evidence_sufficient','unpaid_nigeria_unconfirmed',
})
POLICY_HOLDS = frozenset({'owner_potential_disabled'})
DETAIL_RECHECK = RECOVERABLE - {'source_indexing_permission_pending','evidence_sufficient'}


def stored_reason(description):
    """Only parse engine-generated metadata; never display untrusted job descriptions."""
    m=re.fullmatch(r'([a-z][a-z0-9_]{0,80}); eligibility: (?:unknown|potential|confirmed|excluded)',(description or '').split('\nCW047:',1)[0])
    if not m:
        compact=re.fullmatch(r'([a-z][a-z0-9_]{0,80}):[a-f0-9]{64}',description or '')
        return compact.group(1) if compact and compact.group(1) in EXCLUSIONS else 'unclassified_legacy'
    reason=m.group(1)
    return reason if reason in EXCLUSIONS|RECOVERABLE|POLICY_HOLDS else 'unclassified_legacy'


def summarize(groups):
    """Input is (review_status, description, count); old reasons are historical."""
    totals=Counter(); reasons=Counter()
    for status,desc,n in groups:
        if status not in ('pending','auto_excluded'):continue
        reason=stored_reason(desc)
        if status=='auto_excluded' or reason in EXCLUSIONS: group='excluded'
        elif reason in POLICY_HOLDS:group='policy_hold'
        elif reason in RECOVERABLE:group='evidence_hold'
        else:group='unclassified'
        totals[group]+=n; reasons[(group,reason)]+=n
    return {**{k:totals[k] for k in ('excluded','evidence_hold','policy_hold','unclassified')},
            'total_records':sum(totals.values()),
            'reasons':[{'group':group,'reason':reason,'count':n} for (group,reason),n in reasons.most_common()]}


def record_outcome(candidate_model, source_name, row, url, decision, reason, status, assessment=None):
    """Refresh latest automated outcome; never override an explicit owner rejection."""
    if decision not in ('hold','reject'):raise ValueError('Nonpublication decision required')
    values={'employer':row['employer'][:200],'title':row['title'][:240],
            'location':row.get('location','')[:160],'application_url':url,
            'description':f'{reason}; eligibility: {status}',
            'review_status':'auto_excluded' if decision=='reject' else 'pending'}
    if assessment is not None:
        values['description']+='\nCW047:'+json.dumps(assessment,ensure_ascii=True,separators=(',',':'))
    candidate,created=candidate_model.objects.get_or_create(source_name=source_name,source_id=row['source_id'],defaults=values)
    if not created:
        candidate_model.objects.filter(pk=candidate.pk).exclude(review_status='rejected').update(**values)
    return candidate
