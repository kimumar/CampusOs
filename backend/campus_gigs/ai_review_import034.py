"""AI-work listings are collected as REVIEW CANDIDATES, not published vacancies.
Sources require independent, permitted acquisition. No blanket Nigeria assertions.
"""
from .legacy_fence_r98 import fenced_atomic
from urllib.parse import urlparse
from django.db import transaction
from .models import JobCandidate
from .auto_rules import explicitly_excludes_nigeria, worldwide_hiring_evidence
import re
PLATFORMS={
 'micro1':('micro1.ai',),
 'Mercor':('mercor.com',),
 'Alignerr':('alignerr.com',),
 'OneForma':('oneforma.com',),
 'CrowdGen':('crowdgen.com',),
 'TELUS Digital':('telusdigital.com','telusinternational.ai','jobs.telusdigital.com'),
 'RWS TrainAI':('rws.com',),
 'Toloka':('toloka.ai','toloka.com'),
}

def classify_eligibility(item):
    """No explicit exclusion is not proof of acceptance; retain tentative roles for review."""
    description=str(item.get('source_evidence',''))
    location=str(item.get('location',''))
    if explicitly_excludes_nigeria(description,location): return 'excluded'
    # Missing published restrictions are not an affirmative worldwide hiring statement.
    # Remove metadata phrases before consulting the shared worldwide evidence helper.
    affirmative_evidence = re.sub(
        r'\bno\s+(?:explicit\s+)?(?:country|geographic(?:al)?|location)\s+restrictions?\s+(?:(?:is|are|was|were|has been|have been)\s+)?(?:listed|stated|specified|mentioned|provided|published|disclosed|given|found|known|documented|indicated)\b',
        ' ', description, flags=re.I)
    from .backlog_rules_r81 import explicit_remote_location
    if explicit_remote_location(location) or re.search(r'\b(Nigeria|remote across Africa|West Africa)\b',location,re.I) or re.search(r'\b(?:applicants? (?:in|from) Nigeria (?:are )?(?:eligible|welcome|accepted|invited)|Nigerian applicants? (?:are )?(?:eligible|welcome|accepted|invited)|remote across Africa)\b',description,re.I) or worldwide_hiring_evidence(affirmative_evidence):
        return 'confirmed'
    return 'potential'

def validate_record(item):
    platform=str(item.get('platform','')).strip()
    if platform not in PLATFORMS:raise ValueError('Unknown AI platform')
    title=str(item.get('title','')).strip()
    url=str(item.get('application_url','')).strip()
    parsed=urlparse(url)
    if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('Official HTTPS application URL required')
    if not any(parsed.hostname==host or parsed.hostname.endswith('.'+host) for host in PLATFORMS[platform]):
        raise ValueError('Application URL is not on a permitted official platform domain')
    if not title or len(title)>240:raise ValueError('Actual vacancy title required')
    external_id=str(item.get('external_id','')).strip()
    if not external_id or len(external_id)>160:raise ValueError('Unique vacancy ID required')
    if not item.get('source_evidence'):raise ValueError('Source evidence required')
    # Do not disguise a community signup as a paid opportunity.
    if parsed.path.rstrip('/') in {'','/experts','/join','/signup','/register','/explore','/experts/opportunities','/jobs','/careers','/opportunities','/projects'}:
        raise ValueError('Platform signup or generic listings page is not an individual vacancy')
    if classify_eligibility(item)=='excluded':raise ValueError('Explicit Nigeria/geography exclusion')
    return {'source_name':platform,'source_id':external_id,'employer':platform,'title':title,
       'application_url':url,'location':str(item.get('location',''))[:160],
       'description':('Eligibility status: '+classify_eligibility(item)+'. Evidence: '+str(item.get('source_evidence','')))[:2000]}

def queue_items(items, dry_run=True):
    validated=[validate_record(item) for item in items]
    if dry_run:return len(validated),0
    changed=0
    with fenced_atomic():
        for item in validated:
            obj,created=JobCandidate.objects.get_or_create(
                source_name=item['source_name'],source_id=item['source_id'],
                defaults={**{k:v for k,v in item.items() if k not in {'source_name','source_id'}},'review_status':'pending'})
            changed+=int(created)
    return len(validated),changed
