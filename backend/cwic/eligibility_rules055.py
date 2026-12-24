"""Evidence-backed advisory matching, never a guarantee of eligibility."""
from decimal import Decimal

def validate_criteria(levels,minimum,scale,evidence):
    if not isinstance(levels,list) or len(levels)>30 or any(type(s) is not str or not 1<=len(s.strip())<=40 or s!=s.strip() for s in levels) or len(set(levels))!=len(levels):raise ValueError('Invalid verified levels')
    if not isinstance(evidence,str) or not 1<=len(evidence.strip())<=1000:raise ValueError('Evidence excerpt required')
    if (minimum is None)!=(scale is None):raise ValueError('CGPA and original scale must both be supplied')
    if minimum is not None and (not isinstance(minimum,Decimal) or not isinstance(scale,Decimal) or not minimum.is_finite() or not scale.is_finite() or not 0<=minimum<=scale<=100 or scale<=0):raise ValueError('Invalid CGPA threshold')

def match(*,department,level,departments,levels,minimum=None,scale=None):
    if department is None or level is None:return {'status':'profile_unverified','reasons':['Verified academic membership required']}
    reasons=[]
    if departments and department not in departments:reasons.append('Department not in reviewed criteria')
    if levels and level not in levels:reasons.append('Academic level not in reviewed criteria')
    if reasons:return {'status':'criteria_mismatch','reasons':reasons}
    if minimum is not None:return {'status':'cgpa_review_required','reasons':['Compare your CGPA locally on the original published scale; other conditions may apply']}
    if not departments and not levels:return {'status':'criteria_incomplete','reasons':['No reviewed department or level restriction recorded']}
    return {'status':'academic_match','reasons':['Recorded department and level criteria match; check all original requirements']}


def reviewed_match(item,criteria,m):
    if not criteria or not criteria.verified_at or criteria.verified_at<item.verified_at:
        return {'status':'criteria_incomplete','reasons':['Individual criteria not yet reviewed against the latest listing verification; consult official source']}
    result=match(department=m.unit.department_id if m else None,level=m.level if m else None,departments={d.pk for d in criteria.departments.all()},levels=criteria.levels,minimum=criteria.minimum_cgpa,scale=criteria.cgpa_scale)
    return result|{'evidence_excerpt':criteria.evidence_excerpt,'minimum_cgpa':criteria.minimum_cgpa,'cgpa_scale':criteria.cgpa_scale,'source_url':item.source_url}
