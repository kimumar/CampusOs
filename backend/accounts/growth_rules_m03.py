"""Bounded personal goal definitions; elapsed focus time is not proof of learning."""
from datetime import timedelta

SPECS = {'consistency': (7, 7, 'days'), 'comeback': (30, 24, 'days'), 'hours': (90, 6000, 'minutes')}
FOCUS_MINUTES = 25
DAILY_CAP = 240


def challenge_window(kind, start):
    days, target, unit = SPECS[kind]
    return start + timedelta(days=days - 1), target, unit


def focus_credit(start, finish, *, same_day, prior_minutes):
    """Credit an explicit completed server-clock block only, never client minutes."""
    if type(prior_minutes) is not int or prior_minutes < 0:
        raise ValueError('Invalid prior minutes')
    elapsed = (finish - start).total_seconds()
    if not same_day or elapsed < FOCUS_MINUTES * 60 or elapsed > 120 * 60:
        return 0
    return FOCUS_MINUTES if prior_minutes + FOCUS_MINUTES <= DAILY_CAP else 0


def challenge_progress(kind, day_minutes):
    if kind not in SPECS:
        raise ValueError('Unknown challenge')
    if any(type(v) is not int or v < 0 for v in day_minutes.values()):
        raise ValueError('Invalid day totals')
    _, target, unit = SPECS[kind]
    value = sum(min(v, DAILY_CAP) for v in day_minutes.values()) if unit == 'minutes' else sum(v >= FOCUS_MINUTES for v in day_minutes.values())
    return {'value': value, 'target': target, 'unit': unit, 'achieved': value >= target}


def retention_prompt(last_activity, now):
    if last_activity is None:
        return 'first_focus'
    return 'return_focus' if now - last_activity >= timedelta(days=3) else 'continue_focus'


def verified_focus_days(rows, *, now, zone):
    """Recheck recorded interval validity and exclude overlapping/duplicate evidence.
    This confirms timer consistency only, not learning or reward eligibility.
    """
    totals={};seen=set();prior_end=None
    for row in sorted(rows,key=lambda r:(r['started_at'],r['id'])):
        start,finish=row['started_at'],row['finished_at'];ident=row['id']
        if ident in seen or not finish or finish>now or row['credited_minutes']!=FOCUS_MINUTES:continue
        seen.add(ident);day=row['study_day']
        if start.astimezone(zone).date()!=day or finish.astimezone(zone).date()!=day:continue
        if prior_end is not None and start<prior_end:continue
        credited=focus_credit(start,finish,same_day=True,prior_minutes=totals.get(day,0))
        if credited:
            totals[day]=totals.get(day,0)+credited;prior_end=finish
    return totals
