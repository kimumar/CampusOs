"""Bounded public citation evidence in the existing Logical AI chat path.
Crossref registration records are not proof of peer review, full-text access,
or factual truth. No source text is sent to a model, and no arbitrary URL is fetched.
"""
import hashlib
import http.client
import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import quote, urlencode
from .generation_safety_r128 import screen

HOST='api.crossref.org'
ROOT='https://'+HOST+'/works'
DOI=re.compile(r'10\.\d{4,9}/[-._;()/:a-z0-9]{1,150}',re.I|re.ASCII)
DISCOVER=re.compile(r'^(?:research public sources|find public academic sources)\s*:\s*(.+)$',re.I)
VERIFY=re.compile(r'^verify citation\s*:\s*(.+)$',re.I)
WANTS=re.compile(r'\b(?:citations?|bibliography|literature review|research sources|academic sources|scholarly sources|peer.reviewed (?:papers|articles|sources)|research papers|(?:find|give|provide|list|verify|check|show) (?:me )?(?:academic |scholarly |research )?references|cite (?:your |the )?sources)\b',re.I)
PRIVATE=re.compile(r'\b(?:my|our|mine|student id|matric(?:ulation)?|password|account|address|phone|email|private|confidential|unpublished)\b|@|\b\d{7,}\b',re.I)
STOP={'the','and','of','for','in','on','with','to','a','an','is','are','study','research','effects','effect','about','from','by'}
KINDS={'journal-article','book','book-chapter','proceedings-article','monograph','report','dissertation'}
GUIDE='For public academic evidence, enter “research public sources: topic” or “verify citation: DOI | exact claim”. Use public terms only, not private notes. References are never invented.'

def enabled():
    # Explicit deployment operator opt-in, no paid credentials or new workers.
    return os.environ.get('CW_ACADEMIC_CROSSREF_APPROVED','')=='1'

def request(question):
    if not isinstance(question,str) or len(question)>300:return None
    q=question.strip();m=DISCOVER.fullmatch(q)
    if m:
        topic=' '.join(m[1].split());screen(topic)
        if not 3<=len(topic)<=120 or PRIVATE.search(topic) or not re.fullmatch(r'[\w\s,().+\-–]+',topic) or not tokens(topic):raise ValueError('Enter public academic search keywords only')
        return ('discover',topic,'')
    m=VERIFY.fullmatch(q)
    if m:
        doi,sep,claim=m[1].partition('|');doi=doi.strip().lower();claim=claim.strip()
        if not DOI.fullmatch(doi) or '..' in doi or not sep or not 12<=len(claim)<=180:raise ValueError('Provide a DOI and one exact claim')
        screen(claim)
        return ('verify',doi,claim)
    return None

def explicit(q):
    return isinstance(q,str) and bool(re.match(r'^(?:research public sources|find public academic sources|verify citation)\s*:',q.strip(),re.I))

def wants_research(q):
    return isinstance(q,str) and (explicit(q) or bool(WANTS.search(q)) and not re.search(r'\b(?:my|our|this|the uploaded|selected) (?:lecture |class |school |course )?(?:notes?|documents?|pdf|textbook|excerpt|passage|file)\b',q,re.I))

def tokens(text):return {w for w in re.findall(r'[^\W_]+',text.casefold()) if len(w)>2 and w not in STOP}

class Abstract(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.blocked=0
    def handle_starttag(self,tag,attrs):
        if tag.split(':')[-1] in {'script','style','iframe','object'}:self.blocked+=1
        if tag.split(':')[-1] in {'p','sec','title','br'}:self.parts.append(' ')
    def handle_endtag(self,tag):
        if tag.split(':')[-1] in {'script','style','iframe','object'}:self.blocked=max(0,self.blocked-1)
        if tag.split(':')[-1] in {'p','sec','title'}:self.parts.append(' ')
    def handle_data(self,data):
        if not self.blocked:self.parts.append(data)

def plain(value,cap):
    if type(value) is not str or not value or len(value)>16000:return ''
    parser=Abstract();parser.feed(value);parser.close()
    text=' '.join(''.join(parser.parts).split())
    if not text or len(text)>cap or any(unicodedata.category(c) in {'Cc','Cf','Cs'} for c in text):return ''
    try:screen(text)
    except ValueError:return ''
    return text

def record(item,expected):
    if type(item) is not dict or type(item.get('DOI')) is not str or item['DOI'].lower()!=expected or item.get('type') not in KINDS:return None
    if item.get('update-to') or item.get('updated-by') or item.get('relation',{}).get('is-retracted-by'):return None
    title=item.get('title');title=plain(title[0],240) if isinstance(title,list) and title else ''
    authors=item.get('author');names=[]
    if isinstance(authors,list):
        for a in authors[:3]:
            if not isinstance(a,dict):continue
            n=plain(' '.join(v for v in (a.get('given'),a.get('family'),a.get('name')) if isinstance(v,str)),100)
            if n:names.append(n)
    issued=item.get('issued',{});parts=issued.get('date-parts') if isinstance(issued,dict) else None
    year=parts[0][0] if isinstance(parts,list) and parts and isinstance(parts[0],list) and parts[0] else None
    if not title or not names or type(year) is not int or not 1000<=year<=datetime.now(timezone.utc).year+1:return None
    abstract=plain(item.get('abstract'),4000)
    return {'doi':expected,'title':title,'authors':names,'additional_authors':len(authors)>len(names),'year':year,'abstract':abstract}

def messages(raw):
    if type(raw) is not bytes or len(raw)>2*1024*1024:raise ValueError('Invalid source response')
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result:raise ValueError('Duplicate source field')
            result[k]=v
        return result
    obj=json.loads(raw,object_pairs_hook=unique)
    if not isinstance(obj,dict) or obj.get('status')!='ok' or not isinstance(obj.get('message'),dict):raise ValueError('Source response unavailable')
    return obj['message']

def fetch(url):
    if not enabled():raise ValueError('Public academic provider not approved')
    from .shared_source055n import retrieve
    from .source_cache_rules056 import scope_key
    return retrieve(url,{HOST},'json',fresh=True,scope=scope_key('knowledge',ROOT,'academic-crossref-m39c-approved-v1'))

def exact(abstract,claim):
    # Match only complete normalized sentence spans, preserving decimal/DOI
    # punctuation. Do not treat a fragment after an internal dot as evidence.
    # Reject an ambiguous boundary after abbreviations or initials.
    start=0
    for boundary in list(re.finditer(r'(?<=[.!?])\s+',abstract))+[None]:
        end=boundary.start() if boundary else len(abstract)
        sentence=abstract[start:end]
        if 12<=len(sentence)<=180 and len(sentence.split())<=25 and sentence==claim:
            return sentence,start
        if boundary:
            if re.search(r'(?i)(?:\b(?:e\.g|i\.e|et al|etc|vs|fig|dr|mr|ms|prof|no|approx|ref|eq|vol|pp)|\b[A-Z])\.$',sentence):
                continue
            start=boundary.end()
    return '',None

def research(parsed,*,transport=fetch,check=lambda:None):
    kind,term,claim=parsed;results=[];failed=0
    def get(url):
        check();raw=transport(url);check();return messages(raw),hashlib.sha256(raw).hexdigest()
    if kind=='discover':
        try:payload,_=get(ROOT+'?'+urlencode({'query.bibliographic':term,'rows':3}))
        except PermissionError:raise
        except (ValueError,OSError,RuntimeError,TypeError,http.client.HTTPException,RecursionError):
            check();return 'Public academic discovery is unavailable. No source was verified. Try again later or use an authorized local document.'
        items=payload.get('items');ids=[]
        if not isinstance(items,list):items=[]
        for item in items[:3]:
            d=item.get('DOI') if isinstance(item,dict) else None
            if isinstance(d,str) and DOI.fullmatch(d) and '..' not in d and d.lower() not in ids:ids.append(d.lower())
        ids=ids[:2]
    else:ids=[term]
    for doi in ids:
        url=ROOT+'/'+quote(doi,safe='/')
        try:
            item,digest=get(url);r=record(item,doi)
            if not r:failed+=1;continue
            if kind=='discover' and (not r['abstract'] or not tokens(term)<=tokens(r['title']+' '+r['abstract'])):failed+=1;continue
            evidence,offset=exact(r['abstract'],claim) if claim else ('',None)
            # Discovery returns metadata only; no guessed quotation or claim.
            author='; '.join(r['authors'])+(' et al.' if r['additional_authors'] else '')
            checked=datetime.now(timezone.utc).isoformat(timespec='seconds')
            result=f"{author} ({r['year']}). {r['title']}\nDOI: {r['doi']}\nVerified registration record: {url}\nChecked at: {checked}\nRecord SHA-256: {digest}\n"
            result+=('Public abstract retrieved; full-text access not verified.' if r['abstract'] else 'No accessible abstract; full-text access not verified.')
            if claim:
                result+=('\nExact abstract sentence: “'+evidence+'”\nNormalized abstract offset: '+str(offset)+'; page unavailable. This verifies the quotation, not its scientific truth.' if evidence else '\nClaim support not established. Do not cite this record as evidence for the claim.')
            else:result+=' Lexical topic match only; no claim support established.'
            results.append(result)
        except PermissionError:raise
        except (ValueError,OSError,RuntimeError,TypeError,AttributeError,http.client.HTTPException,RecursionError):failed+=1
    check()
    if not results:return 'No relevant, accessible bibliographic record could be verified. Do not invent or rely on a citation. Try a more specific topic or an authorized document.'
    return ('Public scholarly registration records (not proof of peer review or factual truth).\n\n'+'\n\n'.join(results)+ ('\n\nSome candidates could not be verified.' if failed else '')+'\nCheck the original publication before academic submission.')[:3600]
