"""Campus Gigs growth metrics. Read-only; never inflates published inventory."""
from collections import Counter
from urllib.parse import urlsplit

TARGET_MIX = {
    'support_operations': 200,
    'ai_training_annotation': 180,
    'internships_graduate_nysc': 170,
    'research_writing_education': 130,
    'tech_qa_junior': 120,
    'marketing_sales_design': 120,
    'finance_ngos_other': 80,
}
assert sum(TARGET_MIX.values()) == 1000

# Reporting buckets only; these tags never establish job eligibility.
BUCKET_TAGS = {
    'support_operations': ('support', 'customer', 'operations', 'virtual-assistant', 'administration'),
    'ai_training_annotation': ('ai', 'annotation', 'data-labeling', 'evaluation', 'transcription'),
    'internships_graduate_nysc': ('internship', 'graduate', 'trainee', 'nysc'),
    'research_writing_education': ('research', 'writing', 'education', 'tutoring'),
    'tech_qa_junior': ('software', 'engineering', 'qa', 'testing', 'technical-support'),
    'marketing_sales_design': ('marketing', 'sales', 'design', 'social-media'),
    'finance_ngos_other': ('finance', 'accounting', 'ngo', 'non-profit'),
}

def bucket_for(title, category_slugs=()):
    """Classify for planning, not for job access. Exactly one bucket per job."""
    title = str(title or '').casefold()
    tags = ' '.join(str(s).casefold().replace('-', ' ') for s in category_slugs)
    combined = title+' '+tags
    # Roles with explicit internship/graduate language count as early career.
    words = {
        'internships_graduate_nysc': ('intern', 'graduate', 'trainee', 'nysc', 'apprentice'),
        'ai_training_annotation': ('ai trainer','ai evaluator','ai response evaluator','annotation','annotator','data label','llm','rater','transcrib'),
        'research_writing_education': ('research','writer','editor','tutor','teacher','education','curriculum'),
        'tech_qa_junior': ('software','developer','qa ','quality assurance','test engineer','helpdesk','it support','technical support'),
        'support_operations': ('customer','support','virtual assistant','operations','administrator','data entry','coordinator'),
        'marketing_sales_design': ('marketing','sales','graphic','design','social media','content creator'),
    }
    for bucket, terms in words.items():
        if any(x in combined for x in terms):return bucket
    return 'finance_ngos_other'

def summarize(jobs, target=1000):
    """Input includes ACTIVE published jobs only; do not pass candidates."""
    counts=Counter(); hosts=set(); unique=set();duplicates=0; unknown=0
    for job in jobs:
        title=job.get('title',''); url=job.get('application_url',''); source=job.get('source','')
        # Source+job ID counts stable records without assuming that identical titles are duplicates.
        key=(str(source),str(job.get('external_job_id') or url))
        if key in unique:duplicates+=1;continue
        unique.add(key)
        counts[bucket_for(title,job.get('categories') or ())]+=1
        try:
            host=urlsplit(url).hostname
            if host: hosts.add(host.lower())
            else:unknown+=1
        except ValueError:unknown+=1
    active=len(unique)
    return {'active':active,'target':target,'shortfall':max(0,target-active),
            'estimated_bucket_counts':dict(counts),
            'bucket_targets':TARGET_MIX,
            'distinct_application_hosts':len(hosts),
            'duplicate_source_ids_ignored':duplicates,
            'invalid_or_missing_application_hosts':unknown}
