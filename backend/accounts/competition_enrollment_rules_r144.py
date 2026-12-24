"""Pure enrollment constraints and explicit private-status projection."""
from datetime import datetime


def page(offset, limit):
    if type(offset) is not int or not 0 <= offset <= 500 or type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError('Invalid competition page')
    return offset, limit


def enrollment_open(*, now, starts, enabled, accepting, funded, final, joined,
                    qualified, count, limit, team_available=True):
    if not isinstance(now,datetime) or not isinstance(starts,datetime) or now.utcoffset() is None or starts.utcoffset() is None:
        raise ValueError('Timezone-aware enrollment window required')
    if type(count) is not int or type(limit) is not int or not 0 <= count <= 1000 or not 1 <= limit <= 1000:
        raise ValueError('Invalid roster bounds')
    return (enabled is True and accepting is True and funded is True and final is False
            and joined is False and qualified is True and team_available is True
            and now < starts and count < limit)


def revision(campaign, configuration, timed):
    ids=(campaign,configuration,timed)
    if any(type(x) is not int or not 0 <= x < 2**63 for x in ids) or not campaign or not configuration:
        raise ValueError('Invalid enrollment revision')
    return ':'.join(map(str,ids))


def check_revision(expected, current):
    if not isinstance(expected,str) or expected != current:
        raise ValueError('Competition terms changed. Reload and review.')


def own_status(row):
    # Never accept an entire campaign, assessment plan, scoring row or roster.
    return {k:row[k] for k in ('id','title','kind','mode','starts_at','ends_at',
        'joined','membership_matches','qualification_required','qualified','can_join','state')}
