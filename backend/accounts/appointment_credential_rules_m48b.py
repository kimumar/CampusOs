"""Bounded appointment evidence and private experience reporting, no financial authority."""
import hashlib,json
from datetime import datetime
from .business_rules_m09 import ROLES
VERSION='AMB1-appointment-v1'
PUBLIC_CONSENT=('Publish the appointment record reference, institution, role, recorded activation date, issue date and current validity. '
                'Your name, email, earnings, agreement and service history are not published. Disable sharing to invalidate the link.')
CONSENT_DIGEST=hashlib.sha256(PUBLIC_CONSENT.encode()).hexdigest()


def aware(value):
    return isinstance(value,datetime) and value.utcoffset() is not None


def appointment_snapshot(*,appointment_id,university_id,role,accepted_at,activated_at,policy_id,agreement_digest):
    if any(type(v) is not int or v<1 for v in (appointment_id,university_id,policy_id)) or role not in ROLES:
        raise ValueError('Policy-bound appointment required')
    if not aware(accepted_at) or not aware(activated_at) or accepted_at>activated_at:
        raise ValueError('Reviewed acceptance and activation required')
    if not isinstance(agreement_digest,str) or len(agreement_digest)!=64 or any(c not in '0123456789abcdef' for c in agreement_digest):
        raise ValueError('Recorded agreement required')
    return {'appointment_id':appointment_id,'university_id':university_id,'role':role,'accepted_at':accepted_at.isoformat(), 'activated_at':activated_at.isoformat(),'policy_id':policy_id,'agreement_digest':agreement_digest}


def snapshot_digest(snapshot):
    return hashlib.sha256(json.dumps([VERSION,snapshot],sort_keys=True,separators=(',',':')).encode()).hexdigest()


def current_service(*,state,eligible,activated_at,service_until,periods,now):
    """No inferred service: exactly one canonical open period for the current grant."""
    if state!='active' or eligible is not True or not all(aware(t) for t in (activated_at,service_until,now)) or not activated_at<=now<service_until or len(periods)!=1:
        return False
    start,expiry=periods[0]
    return aware(start) and aware(expiry) and activated_at<=start<=now<expiry and expiry==service_until


def service_intervals(rows,now):
    """Observed intervals only; never claim service after expiry or fabricate prior history."""
    if not aware(now) or len(rows)>100:raise ValueError('Service history requires review')
    intervals=[]
    for start,expiry,closed in rows:
        if not aware(start) or not aware(expiry) or not start<expiry or (closed is not None and (not aware(closed) or not start<=closed<=expiry)):
            raise ValueError('Invalid recorded service interval')
        end=min(expiry,closed if closed is not None else now,now)
        if end<start:raise ValueError('Future service interval requires review')
        intervals.append((start,end))
    intervals.sort()
    if any(intervals[i][0]<intervals[i-1][1] for i in range(1,len(intervals))):raise ValueError('Overlapping service history requires review')
    return [{'start':a.isoformat(),'end':b.isoformat()} for a,b in intervals],int(sum((b-a).total_seconds() for a,b in intervals))
