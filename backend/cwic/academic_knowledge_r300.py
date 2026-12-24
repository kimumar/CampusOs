"""Reviewed public knowledge acquisition. Nothing here enables a network fetch.
Provider responses are candidates, never permission grants. A deployment operator
must independently review both exact source bytes and canonical pack bytes.
No student identifiers, free-form prompts or private documents enter this pipeline.
"""
import hashlib
import json
import re
import unicodedata
from datetime import timedelta
from urllib.parse import urlencode, quote
from .academic_knowledge_pack_r299 import (
    admit, timestamp, text, unique_object, url_ok, PROVIDERS, LICENSES,
)

SLOTS = 8
PACK_LIMIT = 512_000
SOURCE_LIMIT = 2_000_000
STATUS = 'academic_r300'
MAX_GRANT_AGE = timedelta(days=90)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def normal(s):
    return ' '.join(unicodedata.normalize('NFKC', s).casefold().split())


def slot_key(slot):
    if type(slot) is not int or not 0 <= slot < SLOTS:
        raise ValueError('invalid slot')
    return digest(f'campuswalk-reviewed-academic-r300:{slot}'.encode())


def plain(s, cap):
    s = text(s, cap)
    if any(unicodedata.category(c) in {'Cc','Cf','Cs'} for c in s) or any(c in s for c in '<>'):
        raise ValueError('unsafe plain text')
    return s


def grants(raw, now):
    """Operator-controlled, bounded registry; no request can mint an approval."""
    if not raw:
        return {}
    if not isinstance(raw, str) or len(raw.encode('utf-8')) > 64_000:
        raise ValueError('grant registry size')
    entries = json.loads(raw, object_pairs_hook=unique_object)
    if not isinstance(entries, list) or len(entries) > SLOTS:
        raise ValueError('grant registry schema')
    out = {}; identities = set()
    required = {'slot','approved','scope','provider','license','source_url','license_evidence_url','reviewed_at','expires_at','sha256','source_sha256','format','identifier','discipline','attribution'}
    for g in entries:
        if not isinstance(g, dict) or set(g) != required:
            raise ValueError('grant fields')
        slot = g['slot']; slot_key(slot)
        if slot in out or slot in identities: raise ValueError('duplicate grant slot')
        identities.add(slot)
        if g['approved'] is not True or g['scope'] != 'public_academic' or g['provider'] not in PROVIDERS or g['license'] not in LICENSES:
            raise ValueError('public review required')
        if not all(re.fullmatch('[a-f0-9]{64}', g[k]) for k in ('sha256','source_sha256')):
            raise ValueError('exact source and pack hashes required')
        if not all(url_ok(g[k], g['provider']) and '\\' not in g[k] and not any(ord(c)==127 for c in g[k]) for k in ('source_url','license_evidence_url')):
            raise ValueError('source license evidence required')
        reviewed, expires = timestamp(g['reviewed_at']), timestamp(g['expires_at'])
        if reviewed > now or not reviewed < expires <= reviewed + MAX_GRANT_AGE:
            raise ValueError('invalid review period')
        plain(g['discipline'],60); plain(g['attribution'],250); plain(g['identifier'],100)
        if g['format'] == 'mediawiki_query':
            if g['provider'] != 'wikipedia' or g['license'] not in {'CC-BY-SA-3.0','CC-BY-SA-4.0'} or g['source_url'] != 'https://en.wikipedia.org/wiki/'+quote(g['identifier'].replace(' ','_'),safe=''):
                raise ValueError('Wikipedia identity/license')
        elif g['format'] == 'wikidata_entity':
            if g['provider'] != 'wikidata' or g['license'] != 'CC0-1.0' or not re.fullmatch(r'Q[1-9]\d{0,11}',g['identifier']) or g['source_url'] != 'https://www.wikidata.org/wiki/'+g['identifier']:
                raise ValueError('Wikidata identity/license')
        elif g['format'] != 'reviewed_pack':
            raise ValueError('unsupported provider format')
        if expires > now: out[slot] = g
    return out


def request_url(g):
    """Fixed official request shape for the two supported formats; not a fetch."""
    if g['format'] == 'mediawiki_query':
        return 'https://en.wikipedia.org/w/api.php?' + urlencode({'action':'query','format':'json','formatversion':2,'prop':'extracts|revisions','exintro':1,'explaintext':1,'rvprop':'ids|timestamp','titles':g['identifier']})
    if g['format'] == 'wikidata_entity':
        return 'https://www.wikidata.org/w/api.php?' + urlencode({'action':'wbgetentities','format':'json','ids':g['identifier'],'props':'labels|descriptions|info','languages':'en'})
    raise ValueError('reviewed pack requires manual acquisition')


def acquisition_plan(registry, slots, now, *, budget=SOURCE_LIMIT):
    """Bound a single explicitly selected operator acquisition. No network.

    Select by reviewed slot, never by a student query. Manual-pack sources are
    not converted into guessed endpoints. The canonical source admission limit must fit the declared budget; the
    shared transport has its own bounded read. Exact hashes are checked on import.
    """
    if type(budget) is not int or budget != SOURCE_LIMIT:
        raise ValueError('one source response budget required')
    if not isinstance(registry, dict) or not isinstance(slots, (list, tuple)) or len(slots)!=1:
        raise ValueError('select exactly one reviewed slot')
    slot=slots[0]; slot_key(slot)
    g=registry.get(slot)
    if not isinstance(g,dict) or g.get('slot')!=slot:
        raise ValueError('reviewed slot unavailable')
    # Reuse the authoritative grant validator, including expiry and license.
    current=grants(canonical([g]).decode('utf-8'),now).get(slot)
    if current is None: raise ValueError('reviewed slot expired')
    return {'slot':slot,'url':request_url(current),'grant_sha256':grant_key(current),
            'source_sha256':current['source_sha256'],'pack_sha256':current['sha256'],
            'max_source_bytes':SOURCE_LIMIT}


def normalize(raw,g):
    if not isinstance(raw,bytes) or not 0 < len(raw) <= SOURCE_LIMIT or digest(raw) != g['source_sha256']:
        raise ValueError('source bytes mismatch')
    if g['format'] == 'reviewed_pack':
        return raw
    obj = json.loads(raw,object_pairs_hook=unique_object)
    if not isinstance(obj,dict) or 'error' in obj:
        raise ValueError('invalid provider response')
    if g['format'] == 'mediawiki_query':
        pages=obj['query']['pages']
        if not isinstance(pages,list) or len(pages)!=1: raise ValueError('single page required')
        p=pages[0]; revs=p['revisions']
        if p.get('ns')!=0 or p.get('title')!=g['identifier'] or 'missing' in p or type(p['pageid']) is not int or p['pageid']<=0 or len(revs)!=1:
            raise ValueError('page identity')
        r=revs[0]; rev=r['revid']; date=r['timestamp']; summary=p['extract']; topic=p['title']; rid='wp:'+str(p['pageid'])
    elif g['format'] == 'wikidata_entity':
        entities=obj['entities']; ident=g['identifier']
        if set(entities)!={ident}: raise ValueError('single entity required')
        p=entities[ident]
        if p.get('id')!=ident or p.get('type')!='item' or 'missing' in p: raise ValueError('entity identity')
        for group in ('labels','descriptions'):
            if p[group]['en']['language']!='en': raise ValueError('English record required')
        topic=p['labels']['en']['value']; summary=p['descriptions']['en']['value']; rev=p['lastrevid']; date=p['modified']; rid='wd:'+ident
    else: raise ValueError('unsupported format')
    if type(rev) is not int or rev<=0: raise ValueError('revision required')
    timestamp(date)
    # Provider revision time is evidence of this version, not original publication.
    row=dict(id=rid,topic=plain(topic,100),discipline=g['discipline'],summary=plain(' '.join(summary.split()),2000),revision=str(rev),published_at=date,attribution=g['attribution'])
    return canonical({'schema':1,'records':[row]})


def reviewed_rows(pack,g,now):
    rows=admit(pack,g,now,max_bytes=PACK_LIMIT)
    for row in rows:
        for k,cap in [('topic',100),('summary',2000),('discipline',60),('attribution',250)]: plain(row[k],cap)
        if row['discipline']!=g['discipline'] or row['attribution']!=g['attribution']:
            raise ValueError('review metadata mismatch')
    return rows


def prepare(raw,g,now):
    pack=normalize(raw,g)
    reviewed_rows(pack,g,now)
    return pack


def grant_key(g): return digest(canonical(g))


def select(topic,records):
    """Exact public topic lookup; conflict is a review signal, not a truth verdict."""
    key=normal(plain(topic,120)); matches=[r for r in records if normal(r['topic'])==key]
    if not matches: return None
    disciplines={normal(r['discipline']) for r in matches}
    if len(disciplines)>1: return 'Reviewed knowledge is ambiguous. Specify the academic discipline; no meaning was assumed.'
    if len({r['summary'] for r in matches})>1:
        return 'Reviewed sources contain different summaries. Further academic review is required; no single conclusion was selected.'
    matches=sorted(matches,key=lambda r:(r['provider'],r['source_url'],r['revision']))
    refs=[]; seen=set()
    for r in matches:
        ident=(r['source_url'],r['revision'],r['license'],r['attribution'])
        if ident in seen: continue
        seen.add(ident); refs.append(f"{r['attribution']} — {r['source_url']} | revision {r['revision']} | {r['license']} | reviewed {r['reviewed_at']}")
    answer=('Reviewed public study material (not independent proof of factual truth):\n'+matches[0]['summary']+'\n\nSources:\n'+'\n'.join(refs[:2])+('\nAdditional source references omitted: '+str(len(refs)-2)+'.' if len(refs)>2 else ''))
    return answer if len(answer)<=3900 else 'Reviewed material exceeds this answer’s safe display limit. Request one narrower topic; no partial source was shown.'
