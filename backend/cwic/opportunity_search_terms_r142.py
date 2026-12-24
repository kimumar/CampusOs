"""Controlled institutional/commercial search refinement; never a publisher grant."""
from campus_gigs.search_terms_r140 import OPPORTUNITY_ALIASES


def category_for(query):
    if not isinstance(query,str):return None
    q=query.casefold()
    if any(x in q for x in ('corporate','foundation','certification','professional training','oil gas')):return 'commercial education'
    if any(x in q for x in ('enterprise','entrepreneur','innovation','startup','accelerator')):return 'enterprise and innovation'
    if any(x in q for x in ('research','mobility','exchange','conference')):return 'research and mobility'
    if any(x in q for x in ('scholarship','bursary','financial aid','education funding')):return 'institutional funding'
    return None


def refine_query(query,category,term):
    if not isinstance(query,str) or category_for(query)!=category or term not in OPPORTUNITY_ALIASES.get(category,()):return query
    refined=f'{query} {term}'
    return refined if len(refined)<=240 else query
