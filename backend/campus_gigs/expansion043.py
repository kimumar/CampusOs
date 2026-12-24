"""Per-vacancy evidence recovery. No inferred pay, geography or experience."""
import math,re
from html.parser import HTMLParser
from urllib.parse import urlsplit,urljoin
class Text(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('p','li','div','br','h1','h2','h3','h4'):self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag in ('p','li','div','h1','h2','h3','h4'):self.parts.append('\n')
    def handle_data(self,data):self.parts.append(data)

def rotate_after(rows,cursor):
    # stable order avoids starvation caused by last_verified changing between runs
    rows=sorted(rows,key=lambda r:r['source_id'])
    if not cursor:return rows
    i=next((i for i,r in enumerate(rows) if r['source_id']>cursor),0)
    return rows[i:]+rows[:i]

def enrich_from_page(row, records):
    matching=[r for r in records if isinstance(r,dict) and isinstance(r.get('title'),str) and r['title'].strip().casefold()==row['title'].strip().casefold()]
    if len(matching)!=1:return None
    record=matching[0]
    if record.get('url'):
        from .safety036 import canonical,checked
        try:
            original=row['application_url'];url=urljoin(original,str(record['url']));host=urlsplit(original).hostname
            checked(url,{host});checked(original,{host})
            if canonical(url)!=canonical(original):return None
        except (ValueError,TypeError):return None
    new=dict(row);desc=str(row.get('_screening_description',''))
    if isinstance(record.get('description'),str):
        parser=Text();parser.feed(record['description'][:100000]);desc+='\n'+ ''.join(parser.parts)[:10000]
    salary=record.get('baseSalary');salary=salary if isinstance(salary,dict) else {}
    currency=salary.get('currency');value=salary.get('value');value=value if isinstance(value,dict) else {}
    unit=value.get('unitText');amount=value.get('minValue',value.get('value'))
    if currency in ('NGN','USD','GBP','EUR') and unit in ('HOUR','DAY','WEEK','MONTH','YEAR') and type(amount) in (int,float) and math.isfinite(amount) and 0<amount<1e9:
        desc+=f' Salary: {currency} {amount} per {unit.lower()}.'
    exp=record.get('experienceRequirements')
    if isinstance(exp,str) and 1<=len(exp.strip())<=1000:
        desc+='\nExperience requirements: '+exp.strip()
    employment=record.get('employmentType')
    kinds=employment if isinstance(employment,list) else [employment]
    if any(isinstance(x,str) and x.strip().upper() in ('INTERN','INTERNSHIP','APPRENTICESHIP') for x in kinds):
        new['_structured_beginner_r82']=True
    months=exp.get('monthsOfExperience') if isinstance(exp,dict) else None
    # Schema.org permits numeric values encoded as strings; only exact integer months.
    if isinstance(months,str) and re.fullmatch(r'[0-9]{1,3}',months.strip()):months=int(months)
    if type(months) is int and months>=0:
        previous=row.get('_structured_experience_months')
        new['_structured_experience_months']=max(months,previous) if type(previous) is int else months
        if months<=24:
            desc+=' No experience required.' if months==0 else f' {months} months experience required.'
    raw_restrictions=record.get('applicantLocationRequirements')
    restrictions=raw_restrictions if isinstance(raw_restrictions,list) else [raw_restrictions]
    nigeria=any(isinstance(r,dict) and r.get('@type')=='Country' and str(r.get('name','')).strip().casefold() in ('nigeria','ng','nga','federal republic of nigeria') for r in restrictions)
    if raw_restrictions and not nigeria:
        # A structured restriction is not permission to infer worldwide eligibility.
        new['_structured_geography_unresolved']=True
    if str(record.get('jobLocationType','')).upper()=='TELECOMMUTE':
        original_mode=str(new.get('workplace_type','')).strip().lower()
        loc=str(new.get('location',''))
        competing=re.search(r'\b(?:hybrid|on[- ]?site|in[- ]?office)\b',loc+' '+desc,re.I)
        if original_mode in ('','remote','fully remote') and not competing:
            new['workplace_type']='remote'
            if nigeria:
                # Only add evidence to an otherwise neutral location; never replace a foreign location.
                if not loc.strip() or re.fullmatch(r'(?:fully )?remote',loc.strip(),re.I):
                    new['location']='Remote - Nigeria'
                    desc+=' Applicants in Nigeria are eligible.'
    new['_screening_description']=desc
    # Never overwrite original non-neutral location, eligibility or known deadline with weaker evidence.
    if not new.get('deadline') and isinstance(record.get('validThrough'),str):new['deadline']=record['validThrough']
    return new


def enrich_verified_page(row,records,raw):
    """Combine exact structured record and visible vacancy requirements when available."""
    from .beginner_rules_r82 import visible_vacancy_text
    # An explicit ambiguous structured identity cannot be resolved by page prose.
    matching=[r for r in records if isinstance(r,dict) and isinstance(r.get('title'),str) and r['title'].strip().casefold()==row['title'].strip().casefold()]
    enriched=enrich_from_page(row,records)
    if matching and enriched is None:return None
    result=enriched or dict(row)
    text=visible_vacancy_text(raw,row['title'])
    if text:
        old=str(result.get('_screening_description',''))
        # Keep all contrary feed evidence. Do not truncate it to admit a candidate.
        if text not in old:result['_screening_description']=old+'\n'+text
        return result
    return enriched
