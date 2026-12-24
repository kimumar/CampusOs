"""Validate approved ATS discovery records before database review-queue ingest.

No direct student publication. Provider-specific official domains are mandatory.
"""
from urllib.parse import urlsplit
import re

PROVIDERS = {
    'ashby': ('jobs.ashbyhq.com',),
    'smartrecruiters': ('jobs.smartrecruiters.com', 'www.smartrecruiters.com'),
    'workable': ('apply.workable.com', '*.workable.com'),
}

def _official(host, patterns):
    for pattern in patterns:
        if pattern.startswith('*.') and host.endswith(pattern[1:]) and host != pattern[2:]:
            return True
        if host == pattern: return True
    return False

def validate_candidate(record):
    if not isinstance(record,dict): raise ValueError('Invalid candidate record')
    provider=str(record.get('provider','')).strip().lower()
    if provider not in PROVIDERS:raise ValueError('Unsupported ATS provider')
    url=str(record.get('application_url','')).strip()
    parts=urlsplit(url)
    if (parts.scheme != 'https' or not parts.hostname or parts.username or parts.password
            or not _official(parts.hostname, PROVIDERS[provider])):
        raise ValueError('Official HTTPS vacancy URL required')
    title=str(record.get('title','')).strip()
    source=str(record.get('source','')).strip()
    source_id=str(record.get('source_id','')).strip()
    employer=str(record.get('employer','')).strip()
    if (not title or not source or not source_id or not employer
            or len(title)>240 or len(source)>120 or len(source_id)>160 or len(employer)>200):
        raise ValueError('Missing or oversized source, role, employer, or ID')
    if not record.get('review_required') or record.get('reuse_approved') or record.get('nigeria_eligible'):
        raise ValueError('Candidates must remain unapproved and in review')
    # Only store limited source facts and an outbound official link.
    return {
        'source_name': f'{provider}:{source}'[:120],
        'source_id': source_id,
        'employer': employer,
        'title': title,
        'location': str(record.get('location') or '')[:160],
        'description': ('Official provider listing; pending human review. '
                        'Nigeria eligibility, experience level, compensation and availability not verified.'),
        'application_url':url[:1200],
    }

def extract_review_candidates(report):
    if not isinstance(report,dict) or not isinstance(report.get('candidates'),list):
        raise ValueError('A review candidate report is required')
    if len(report['candidates'])>40000: raise ValueError('Candidate report too large')
    seen=set();records=[];errors=[]
    for idx,item in enumerate(report['candidates']):
        try:
            value=validate_candidate(item)
            key=(value['source_name'],value['source_id'])
            if key not in seen:seen.add(key);records.append(value)
        except (ValueError,TypeError) as e:
            errors.append({'row':idx,'reason':str(e)[:140]})
    return records,errors
