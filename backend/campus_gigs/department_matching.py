"""Department-to-career families; data in code, no per-student/department rows."""
import re

FAMILIES = {
  "economics": ("economics", "econometrics", "development economics", "economic"),
  "politics": ("political science", "politics", "international relations", "public administration", "peace and conflict", "peace studies", "diplomacy", "security studies"),
  "english": ("english", "literature", "literary studies", "linguistics", "foreign languages", "french", "arabic", "yoruba", "igbo", "hausa", "translation"),
  "computing": ("computer science", "software engineering", "information technology", "information systems", "cybersecurity", "data science", "informatics"),
  "physical_sciences": ("physics", "chemistry", "mathematics", "statistics", "geology", "geophysics", "industrial chemistry"),
  "biological_sciences": ("biology", "biochemistry", "microbiology", "biotechnology", "zoology", "botany", "genetics"),
  "engineering": ("engineering", "mechatronics", "robotics", "aeronautics", "petroleum", "telecommunications"),
  "agriculture": ("agriculture", "agronomy", "crop science", "animal science", "fisheries", "forestry", "soil science", "agricultural economics", "food science", "food technology", "agricultural extension", "animal production", "horticulture"),
  "health": ("public health", "nursing", "medicine", "pharmacy", "physiotherapy", "medical laboratory", "nutrition", "anatomy", "radiography", "dentistry", "veterinary", "optometry", "occupational therapy", "medical rehabilitation"),
  "education": ("education", "curriculum", "educational management", "guidance and counselling", "early childhood"),
  "business": ("accounting", "business administration", "finance", "banking", "marketing", "insurance", "entrepreneurship", "actuarial", "business management", "taxation", "human resource", "procurement", "cooperative studies"),
  "social_sciences": ("sociology", "psychology", "social work", "demography", "anthropology", "gender studies", "criminology"),
  "arts": ("history", "philosophy", "religious studies", "theatre arts", "music", "fine arts", "creative arts", "mass communication", "journalism", "communication", "film studies", "broadcasting", "performing arts", "visual arts"),
  "law": ("law", "legal studies", "criminology and security"),
  "environment": ("geography", "environmental", "urban planning", "architecture", "estate management", "building technology", "quantity surveying", "surveying", "landscape architecture", "meteorology", "marine science"),
  "hospitality": ("hospitality", "tourism", "hotel management", "leisure studies"),
}
# Conservative shared roles are offered to any discipline only when their employer requirements allow.
CAREERS = {
 "economics": ("economic-research", "policy-research", "market-research", "financial-analysis", "data-support", "research", "social-research", "general"),
 "politics": ("governance", "policy-research", "ngo-programmes", "social-research", "communications", "research", "general"),
 "english": ("editing", "writing", "publishing", "communications", "language-services", "research", "general"),
 "computing": ("software", "it-support", "data-support", "software-testing", "general"),
 "physical_sciences": ("laboratory", "research", "data-support", "technical", "tutoring", "general"),
 "biological_sciences": ("laboratory", "research", "health-programmes", "data-support", "general"),
 "engineering": ("engineering", "technical", "quality-control", "energy", "general"),
 "agriculture": ("agriculture", "agribusiness", "environment", "research", "general"),
 "health": ("health-programmes", "research", "clinical-support", "data-support", "general"),
 "education": ("tutoring", "education", "curriculum", "research", "general"),
 "business": ("finance", "accounting", "marketing", "operations", "general"),
 "social_sciences": ("social-research", "ngo-programmes", "policy-research", "market-research", "general"),
 "arts": ("writing", "communications", "arts", "research", "general"),
 "law": ("legal", "policy-research", "compliance", "general"),
 "environment": ("environment", "gis", "planning", "sustainability", "general"),
 "hospitality": ("hospitality", "tourism", "operations", "general"),
}

def normalize(text):
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()

def career_slugs(department):
    name = normalize(department)
    hits = set()
    if not name: return {"general"}
    for family, terms in FAMILIES.items():
        if any(normalize(term) in name for term in terms): hits.update(CAREERS[family])
    return hits or {"general"}

# M42C: bounded advisory ranking over already-authorized listing projections.
# Never treats a department, interest or absence of evidence as a qualification.
MAX_MATCH_CANDIDATES = 200
MATCH_NOTICE = ('Suggested from at most 200 currently authorized listings, not an eligibility or income guarantee. '
                'Confirm official requirements, hours and deadlines. Optional skills/hours are self-declared for this search only.')


def matching_context(query):
    """Explicit minimal inputs only; no inference from private documents or timetable.
    Syntax: remote internship; skills: Python, SQL; hours: 15
    The ordinary search text remains a title/employer/category search.
    """
    from .skills046d import CONCEPTS
    if not isinstance(query,str) or len(query)>120 or any(ord(c)<32 for c in query):
        raise ValueError('Invalid career search')
    parts=query.split(';'); text=normalize(parts[0]); skills=set(); hours=None
    lookup={normalize(alias):skill for skill,aliases in CONCEPTS.items() for alias in aliases}
    lookup.update({normalize(skill):skill for skill in CONCEPTS})
    for part in parts[1:]:
        key,sep,value=part.strip().partition(':')
        if not sep:raise ValueError('Use skills: or hours: after the search term')
        if key.lower()=='skills' and not skills:
            names=[normalize(x) for x in value.split(',')]
            if not 1<=len(names)<=12 or any(x not in lookup for x in names):raise ValueError('Use recognized skill names')
            skills={lookup[x] for x in names}
        elif key.lower()=='hours' and hours is None:
            if not re.fullmatch(r'\s*\d{1,2}\s*',value) or not 1<=int(value)<=84:raise ValueError('Enter 1–84 available hours per week')
            hours=int(value)
        else:raise ValueError('Invalid or repeated career preference')
    roles={'internship':r'\b(?:internships?|intern|siwes)\b','freelance':r'\bfreelance\b','part_time':r'\bpart time\b','entry_level':r'\b(?:entry level|junior|beginner|no experience)\b','short_contract':r'\bshort term\b','full_time':r'\bfull time\b'}
    requested=[k for k,v in roles.items() if re.search(v,text)]
    mode=next((m for m in ('remote','hybrid','onsite') if re.search(r'\b'+m+r'\b',text)),None)
    flexible=bool(re.search(r'\bflexible\b',text))
    paid=bool(re.search(r'\bpaid\b',text))
    for pattern in roles.values():text=re.sub(pattern,' ',text)
    text=re.sub(r'\b(?:remote|hybrid|onsite|flexible|paid|jobs?|gigs?|work|roles?|placements?|opportunities|for me|recommend|suggest|find|match|please)\b',' ',text)
    return {'text':' '.join(text.split()),'skills':skills,'hours':hours,'mode':mode,'flexible':flexible,'roles':requested,'paid':paid}


def advisory_match(row, context, *, department='', state='', verified_enrollment=False):
    """Rank on recorded signals, with unknowns explicitly distinct from negatives."""
    from .skills046d import CONCEPTS
    facts=row.get('student_work_evidence'); facts=facts if isinstance(facts,dict) else {}
    conflicts=facts.get('conflicts'); conflicts=conflicts if isinstance(conflicts,list) else []
    role_types=facts.get('role_types'); role_types=set(x for x in role_types if isinstance(x,str)) if isinstance(role_types,list) else set()
    skills={}; raw=row.get('skill_evidence')
    for item in (raw[:40] if isinstance(raw,list) else []):
        if isinstance(item,dict) and isinstance(item.get('skill'),str) and item['skill'] in CONCEPTS and item.get('level') in ('required','preferred','mentioned'):
            skill=item['skill']; level=item['level']; weights={'mentioned':0,'preferred':1,'required':2}
            if skill not in skills or weights[level]>weights[skills[skill]]:skills[skill]=level
    declared=context['skills']; matched=sorted(declared & skills.keys()); required={k for k,v in skills.items() if v=='required'}
    missing=sorted(required-declared) if declared else []
    # Missing from a partial declaration is not proof of missing competence.
    reasons=[]; checks=[]
    eligibility=row.get('nigeria_eligibility_status'); confirmed=eligibility=='confirmed'
    if confirmed:reasons.append('Nigeria eligibility supported by listing evidence')
    else:checks.append('Nigeria eligibility not confirmed; check official restrictions')
    categories=row.get('category_slugs',[])
    dept=bool((career_slugs(department)-{'general'}) & set(categories)) if isinstance(categories,list) else False
    if dept:reasons.append('Matches your department’s career category (not a qualification check)')
    if state and row.get('state')==state and row.get('arrangement') in ('hybrid','onsite'):reasons.append('In your selected state')
    role_match=bool(set(context['roles']) & role_types) and 'role_type_conflict' not in conflicts
    student_friendly=bool(role_types & {'internship','part_time','freelance','entry_level','short_contract'}) and 'role_type_conflict' not in conflicts
    if role_match:reasons.append('Requested role type supported by listing evidence')
    elif context['roles']:checks.append('Requested role type not confirmed')
    if student_friendly:reasons.append('Student-friendly role type recorded')
    flexible=facts.get('flexibility')=='flexible' and 'flexibility_conflict' not in conflicts
    if flexible:reasons.append('Flexible hours explicitly stated')
    elif context['flexible']:checks.append('Flexible schedule not confirmed')
    if row.get('experience_status')=='supported':reasons.append('Beginner suitability supported by listing evidence')
    else:checks.append('Check experience requirements')
    if matched:reasons.append('Self-declared skill overlap: '+', '.join(matched))
    if missing:checks.append('Required skills not yet confirmed by you: '+', '.join(missing))
    if required and not declared:checks.append('Compare listed required skills with your own experience')
    hours=facts.get('weekly_hours'); available=context['hours']; fit=0
    if available is not None:
        if facts.get('hours_status')=='supported' and 'weekly_hours_conflict' not in conflicts and isinstance(hours,list) and len(hours)==2 and all(type(x) is int for x in hours) and 0<hours[0]<=hours[1]<=84:
            if hours[1]<=available:fit=2; reasons.append('Recorded weekly hours fit your declared availability')
            elif hours[0]>available:fit=-2; checks.append('Recorded minimum weekly hours exceed your declared availability')
            else:fit=-1;checks.append('Recorded hours may exceed your declared availability')
        else:checks.append('Weekly hours not confirmed; check schedule')
    qualifications=facts.get('qualification_signals')
    if isinstance(qualifications,list):
        if 'enrolled_student' in qualifications:
            if verified_enrollment:reasons.append('Verified academic membership recorded; confirm employer enrollment requirement')
            else:checks.append('Enrollment requirement not verified in your Campus Walk records')
        other=[x.replace('_',' ') for x in qualifications if isinstance(x,str) and x!='enrolled_student']
        if other:checks.append('Review recorded qualification requirements: '+', '.join(other))
    if row.get('payment_status')!='paid':checks.append('No confirmed paid compensation; review the listing')
    if conflicts:checks.append('Conflicting listing evidence; verify with publisher')
    score=(fit>=0, role_match if context['roles'] else student_friendly, bool(matched),len(matched),fit,dept,confirmed,flexible,row.get('arrangement')=='remote',row.get('experience_status')=='supported',row.get('payment_status')=='paid')
    return {'recommendation_reasons':reasons,'match_checks':checks,'matched_skills':matched,'unconfirmed_required_skills':missing,'score':score}


def ranked_candidates(rows,context,*,department='',state='',verified_enrollment=False):
    ranked=[]
    for row in rows[:MAX_MATCH_CANDIDATES]:
        if row.get('nigeria_eligibility_status')=='excluded':continue
        if context['mode'] and row.get('arrangement')!=context['mode']:continue
        facts=row.get('student_work_evidence')
        if context['roles'] and isinstance(facts,dict) and not facts.get('conflicts'):
            declared_roles=facts.get('role_types')
            if isinstance(declared_roles,list) and declared_roles and not any(r in declared_roles for r in context['roles']):
                # Entry-level and part-time are not mutually exclusive; retain a
                # row unless evidence specifically conflicts with requested internship/freelance/full/part-time.
                incompatible=({'full_time'} if 'part_time' in context['roles'] else set()) | ({'part_time'} if 'full_time' in context['roles'] else set())
                if set(declared_roles)&incompatible:continue
        result=advisory_match(row,context,department=department,state=state,verified_enrollment=verified_enrollment)
        score=result.pop('score')
        ranked.append((score,str(row.get('last_verified') or ''),int(row['id']),{**row,**result}))
    ranked.sort(key=lambda item:item[:3],reverse=True)
    return [item[3] for item in ranked]
