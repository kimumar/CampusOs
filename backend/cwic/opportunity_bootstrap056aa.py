"""Original factual link records and narrowly scoped public-license discovery.
No synthetic inventory, private data, inferred publisher endorsement or deadline renewal.
"""
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from html.parser import HTMLParser

REVIEWED = datetime(2026,12,5,tzinfo=timezone.utc)
MARKER = 'Campus Walk editorial link review 056.08A: '
RECORDS = (
    ('NLNG Undergraduate Scholarship Scheme 2026/27', 'https://nlngscholarships.smapply.io/prog/ugss/', '2026-12-31T22:59:00+00:00', 'unknown', 'Nigerian residents aged 16–25 in first year at a federal or state university; UTME score of at least 200 and additional academic criteria. Apply free on the official portal.', '31 December 2026, 23:59 WAT'),
    ('Femi Bewaji Undergraduate Scholarship', 'https://www.femibewajifoundation.org/programs/undergraduate', '2027-01-07T23:00:00+00:00', 'partially_funded', 'Nigerian public-university undergraduates, excluding first year; ages 15–24, minimum GPA 3/4 or equivalent and financial need. Tuition support up to NGN 350,000 yearly; living costs not covered.', '8 January 2027; time unspecified (conservative early cutoff)'),
    ('Commonwealth Shared Scholarships 2027/28', 'https://cscuk.fcdo.gov.uk/scholarships/commonwealth-shared-scholarships-applications/', '2026-12-08T16:00:00+00:00', 'fully_funded', 'Eligible Nigerian postgraduate applicants for approved UK masters courses; financial need, academic requirements and university admission apply. Tuition and living support.', '8 December 2026, 16:00 GMT'),
    ('Sciences Po Mastercard Foundation graduate scholarship', 'https://www.sciencespo.fr/students/en/fees-funding/bursaries-financial-aid/mastercard-foundation-scholarships/graduate-study/', '2026-12-13T23:00:00+00:00', 'fully_funded', 'Eligible African applicants, including Nigerians, under 35 without a masters degree; institutional/bridge/refugee criteria and admission requirements apply. Funding covers eligible study and living needs.', '14 December 2026; time unspecified (conservative early cutoff)'),
)
# ERC-owned text is CC BY 4.0; exclude third-party content, images, logos and other sites.
# GOV.UK is deliberately not commissioned: paid links need separate permission.
DECLARATIONS = ({'domain':'opportunities','publisher':'European Research Council','host':'erc.europa.eu','path_prefix':'/apply-grant/','permission_url':'https://erc.europa.eu/legal-notice','basis':'ERC legal notice: ERC/EU-owned text under CC BY 4.0, attribution and changes indicated. No logos, third-party works or external sites. Public access and robots rules remain mandatory; not publisher endorsement. Scope reviewed 2026-12-05.','expires_at':'2027-03-05T00:00:00Z','seeds':[{'url':'https://erc.europa.eu/apply-grant','format':'hub'},{'url':'https://erc.europa.eu/apply-grant/starting-grant','format':'hub'},{'url':'https://erc.europa.eu/apply-grant/consolidator-grant','format':'hub'}]},)
DIRECT_TITLES = {'https://erc.europa.eu/apply-grant/starting-grant':'Starting Grant','https://erc.europa.eu/apply-grant/consolidator-grant':'Consolidator Grant'}

def fresh_records(now):
    if not REVIEWED <= now < REVIEWED + timedelta(days=7):return []
    return [r for r in RECORDS if datetime.fromisoformat(r[2])>now]

def editorial_data(item,now):
    if not item.evidence.startswith(MARKER) or not item.verified_at or not REVIEWED<=item.verified_at<=now or not REVIEWED<=now<REVIEWED+timedelta(days=7):return None
    for title,url,deadline,funding,note,date_label in fresh_records(now):
        if item.source_url==url and item.title==title and item.deadline==datetime.fromisoformat(deadline) and item.evidence==MARKER+note:
            return {'funding_status':funding,'funding_excerpt':'','deadline_excerpt':'','editorial_note':note,'published_deadline':date_label,'source_attribution':'Original factual summary checked on 5 December 2026; confirm on the linked provider page.'}
    return None

class Heading(HTMLParser):
    def __init__(self):super().__init__();self.inside=False;self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag=='h1':self.inside=True
    def handle_endtag(self,tag):
        if tag=='h1':self.inside=False
    def handle_data(self,data):
        if self.inside:self.parts.append(data)

def direct_seed_candidate(raw,url):
    expected=DIRECT_TITLES.get(url)
    if not expected:return []
    h=Heading();h.feed(raw.decode('utf-8'));title=' '.join(' '.join(h.parts).split())
    if title.casefold() not in (expected.casefold(),('ERC '+expected).casefold()):return []
    return [{'title':title,'source_url':url,'category':'grant','evidence':'Unverified official research funding page; independent verification required.','deadline':None}]

def bootstrap(now):
    import os,json
    from django.db import transaction
    from .models import Opportunity,OpportunityPublisherGrant056Y
    from .autonomous_opportunities056 import policies,register
    from .autonomous_source_rules056 import grants
    from .publisher_directory_rules056 import overlap
    from .services import record_event
    stats={'editorial_created':0,'publisher_grants_created':0,'seed_sources_created':0}
    if not REVIEWED<=now<REVIEWED+timedelta(days=7):return stats
    with transaction.atomic():
        for declaration in DECLARATIONS:
            for policy in grants(json.dumps([declaration]),now):
                # Do not override a revoked owner decision or an overlapping scope.
                existing=OpportunityPublisherGrant056Y.objects.filter(digest=policy['digest']).first()
                if existing is None and not any(overlap(policy,x) for x in policies(now)):
                    row=OpportunityPublisherGrant056Y.objects.create(digest=policy['digest'],declaration=declaration,reviewed_by=None)
                    record_event(key=f'opportunity.publisher.bootstrap:{row.pk}',kind='opportunity.publisher.commissioned',payload={'grant_id':row.pk,'actor':'bundled_public_license_review_05608a'})
                    stats['publisher_grants_created']+=1
                for seed in policy['seeds']:
                    stats['seed_sources_created']+=int(register(seed['url'],seed['format'],'',now))
        if os.environ.get('CW_OPPORTUNITY_AUTO_PUBLISH','1')=='1':
            for title,url,deadline,funding,note,label in fresh_records(now):
                row,created=Opportunity.objects.get_or_create(source_url=url,defaults={'title':title,'category':'scholarship','deadline':datetime.fromisoformat(deadline),'evidence':MARKER+note,'verified_at':REVIEWED,'published':True})
                if created:
                    record_event(key=f'opportunity.editorial.bootstrap:{row.pk}',kind='opportunity.editorial.bootstrap',payload={'opportunity_id':row.pk,'reviewed_at':REVIEWED.isoformat()})
                    stats['editorial_created']+=1
    return stats
