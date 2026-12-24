"""Pure recruitment publication guard; no payment-based verification."""
from datetime import timedelta

def publication_terms(arrangement,state,eligibility,compensation,deadline,now,states):
    if arrangement not in ('remote','onsite','hybrid') or eligibility not in ('confirmed','potential') or compensation not in ('paid','undisclosed'):raise ValueError('Reviewed eligible paid or undisclosed vacancy required')
    if (arrangement=='remote' and state) or (arrangement!='remote' and (state not in states or eligibility!='confirmed')):raise ValueError('Exact eligible work location required')
    if deadline is None or deadline.utcoffset() is None or not now<deadline<=now+timedelta(days=90):raise ValueError('Future deadline within 90 days required')
    return True


def approval_matches(partner, vacancy):
    return bool(partner and vacancy and partner.payload.get('state')=='approved' and
                partner.payload.get('identity')==vacancy.payload.get('partner') and
                partner.pk==vacancy.payload.get('partner_revision'))


def official_listing_text(raw,title):
    """Require current, visible, title-bound source text rather than a generic HTTP 200."""
    import re
    from campus_gigs.beginner_rules_r82 import VisibleVacancy
    if not isinstance(raw,bytes) or not 1<=len(raw)<=1_000_000:raise ValueError('Invalid official page')
    parser=VisibleVacancy();parser.feed(raw.decode('utf-8','strict'));parser.close()
    normalize=lambda x:' '.join(re.findall(r'\w+',x.casefold()))
    if parser.invalid or parser.stack or len(parser.headings)!=1 or normalize(parser.headings[0])!=normalize(title):raise ValueError('Current official title not verified')
    lines=[' '.join(x.split()) for x in ''.join(parser.parts).splitlines() if x.strip()]
    text='\n'.join(lines)
    if not 40<=len(text)<=24000 or re.search(r'(?im)^\s*(?:other|related|similar|recommended) (?:jobs|vacancies|positions|openings)\b',text):raise ValueError('Ambiguous official vacancy')
    return text
