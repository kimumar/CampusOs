"""Controlled role vocabulary for optional search query refinement, never eligibility."""
import json
from cwic.career_ai_rules_r139 import digest,evidence_text

ALIASES={
 'customer support':('customer success associate','client services trainee','customer care assistant'),
 'technical support':('IT helpdesk trainee','service desk assistant','technical support associate'),
 'virtual assistant administration':('administrative coordinator trainee','operations support assistant','virtual office assistant'),
 'accounting finance':('accounts payable trainee','finance operations assistant','junior audit associate'),
 'marketing social media':('marketing operations trainee','community engagement assistant','digital campaign associate'),
 'design writing translation':('editorial assistant','junior content designer','localization assistant'),
 'AI data annotation evaluation':('data labeling associate','search quality evaluator','AI training generalist'),
 'research education tutoring':('research support assistant','learning support associate','education programme trainee'),
 'engineering agriculture environment':('graduate technical associate','maintenance engineering trainee','environmental monitoring assistant'),
 'software developer QA testing':('software testing trainee','junior application support','quality assurance associate'),
 'paid internship graduate trainee':('graduate development programme','industrial attachment trainee','early careers associate'),
 'NGO operations':('programme support assistant','development operations trainee','community project associate'),
 'public health laboratory assistant':('laboratory support trainee','health programme assistant','public health research associate'),
 'legal research assistant':('legal operations trainee','legal research associate','compliance assistant'),
 'retail operations logistics':('supply chain trainee','inventory operations assistant','logistics associate'),
 'renewable energy technician':('solar installation trainee','energy operations assistant','renewable power technician'),
}
OPPORTUNITY_ALIASES={
 'institutional funding':('tuition fee waiver','student bursary award','financial aid open call'),
 'research and mobility':('visiting research studentship','academic mobility grant','summer research placement'),
 'enterprise and innovation':('student venture seed grant','innovation challenge open call','youth accelerator programme'),
 'commercial education':('corporate foundation scholarship','industry skills academy','professional certification sponsorship'),
}
REASON='search_terms_r140' 

def candidates(category):
    terms=ALIASES.get(category,OPPORTUNITY_ALIASES.get(category,()))
    return '\n'.join(terms) if terms else ''

def checked_term(text,start,length):
    evidence_text(text)
    if text not in tuple('\n'.join(v) for v in (*ALIASES.values(),*OPPORTUNITY_ALIASES.values())):raise ValueError('Unknown controlled vocabulary')
    if type(start) is not int or type(length) is not int or not 0<=start<len(text) or not 1<=length<=80 or start+length>len(text):raise ValueError('Invalid search term range')
    end=start+length
    if (start and text[start-1]!='\n') or (end<len(text) and text[end]!='\n'):raise ValueError('Incomplete search term')
    term=text[start:end]
    if term not in text.splitlines():raise ValueError('Not an allowed search term')
    return term

def parse_term(raw,text):
    if not isinstance(raw,dict) or raw.get('done') is not True or raw.get('done_reason')!='stop' or not isinstance(raw.get('response'),str) or len(raw['response'])>512:raise ValueError('Incomplete term selection')
    def unique(pairs):
        obj={}
        for k,v in pairs:
            if k in obj:raise ValueError('Duplicate term key')
            obj[k]=v
        return obj
    obj=json.loads(raw['response'],object_pairs_hook=unique)
    if not isinstance(obj,dict) or set(obj)!={'quote'} or not isinstance(obj['quote'],str):raise ValueError('Invalid term selection')
    term=obj['quote']
    if not term:return None
    if term not in text.splitlines():raise ValueError('Invented search term')
    start=text.index(term);checked_term(text,start,len(term));return start,len(term)

def cache_key(category,text,policy):
    if candidates(category)!=text or not text:raise ValueError('Unknown category')
    return digest([REASON,'opportunities' if category in OPPORTUNITY_ALIASES else 'gigs',category,text,policy])
