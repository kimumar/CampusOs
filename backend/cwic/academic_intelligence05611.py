"""Deterministic, explainable academic intelligence for Campus Walk 056.11A.

No grades, mastery, deadlines or evidence are invented. Inputs are explicit
student records or server-recorded app activity. All scoring weights are versioned.
"""
from __future__ import annotations
from datetime import date, datetime, timedelta
from math import ceil

ALGORITHM_VERSION = 'exam-rescue-1.2'
MAX_PLANNING_DAYS = 366
MIN_BLOCK_MINUTES = 15
MAX_BLOCK_MINUTES = 50
CHALLENGE_VERSION = 'academic-comeback-1.0'
BUFFER_PERCENT = 15
PRIORITY_WEIGHTS = {
    'urgency': .32,
    'knowledge_gap': .28,
    'difficulty': .12,
    'course_weight': .10,
    'historical_recurrence': .08,
    'overdue_revision': .07,
    'deadline_risk': .03,
}


def _day(value):
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    if not isinstance(value, str):
        raise ValueError('Date must be an ISO date')
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError('Date must be an ISO date') from exc


def _number(value, low, high, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f'{name} must be numeric')
    result = float(value)
    if not low <= result <= high:
        raise ValueError(f'{name} must be between {low} and {high}')
    return result


def urgency_score(exam_date, today):
    days = (_day(exam_date) - _day(today)).days
    if days <= 0: return 100
    if days <= 1: return 95
    if days <= 3: return 80
    if days <= 7: return 65
    if days <= 14: return 45
    if days <= 30: return 25
    return 10


def score_topic(topic, *, today, max_credit_units):
    exam_date = _day(topic['exam_date'])
    days_left = (exam_date - _day(today)).days
    difficulty = _number(topic.get('difficulty', 3), 1, 5, 'difficulty')
    mastery_input = topic.get('mastery_percent')
    mastery = None if mastery_input is None else _number(mastery_input, 0, 100, 'mastery_percent')
    recurrence = _number(topic.get('historical_recurrence_percent', 0), 0, 100, 'historical_recurrence_percent')
    credits = _number(topic.get('credit_units', 1), 1, 10, 'credit_units')
    urgency = urgency_score(exam_date, today)
    gap = 60 if mastery is None else 100 - mastery
    difficulty_norm = ((difficulty - 1) / 4) * 100
    course_weight = min(100, credits / max(1, max_credit_units) * 100)
    overdue = 100 if topic.get('revision_overdue') is True else 0
    deadline_risk = 100 if days_left <= 3 else 70 if days_left <= 7 else 40 if days_left <= 14 else 10
    components = {
        'urgency': urgency,
        'knowledge_gap': gap,
        'difficulty': difficulty_norm,
        'course_weight': course_weight,
        'historical_recurrence': recurrence,
        'overdue_revision': overdue,
        'deadline_risk': deadline_risk,
    }
    score = sum(components[k] * PRIORITY_WEIGHTS[k] for k in PRIORITY_WEIGHTS)
    return round(score, 2), components


def build_exam_rescue_plan(topics, *, daily_available_minutes, today=None,
                           unavailable_dates=(), buffer_percent=BUFFER_PERCENT, available_minutes_by_date=None):
    """Build a date-level plan; time-of-day is deliberately not fabricated.

    `daily_available_minutes` means time the student confirms remains after
    lectures, work, travel, meals and rest. Each topic is scheduled before its
    own examination date. Infeasible minutes are reported as a shortfall.
    """
    today = _day(today or date.today())
    if not isinstance(topics, list) or not 1 <= len(topics) <= 100:
        raise ValueError('Provide between 1 and 100 topics')
    if isinstance(daily_available_minutes, bool) or not isinstance(daily_available_minutes, int) or not 0 <= daily_available_minutes <= 180:
        raise ValueError('Daily available minutes must be between 0 and 180')
    if isinstance(buffer_percent, bool) or not isinstance(buffer_percent, int) or not 0 <= buffer_percent <= 40:
        raise ValueError('Invalid recovery buffer')
    unavailable = {_day(x) for x in unavailable_dates}
    if available_minutes_by_date is None:
        available_minutes_by_date = {}
    if not isinstance(available_minutes_by_date, dict) or len(available_minutes_by_date) > MAX_PLANNING_DAYS:
        raise ValueError('Invalid daily availability overrides')
    overrides = {}
    for raw_day, minutes in available_minutes_by_date.items():
        day = _day(raw_day)
        if isinstance(minutes, bool) or not isinstance(minutes, int) or not 0 <= minutes <= 180:
            raise ValueError('Daily availability must be between 0 and 180 minutes')
        if day >= today + timedelta(days=MAX_PLANNING_DAYS):
            raise ValueError('Availability date exceeds planning horizon')
        if day >= today:
            overrides[day] = minutes
    normalized = []
    max_credits = 1
    for index, raw in enumerate(topics):
        if not isinstance(raw, dict): raise ValueError('Each topic must be an object')
        topic = dict(raw)
        topic_id = str(topic.get('id') or f'topic-{index+1}')[:80]
        title = topic.get('topic')
        if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160:
            raise ValueError('Every topic needs a title of at most 160 characters')
        course_code = str(topic.get('course_code') or '').strip()[:40]
        course_name = str(topic.get('course_name') or '').strip()[:160]
        exam = _day(topic.get('exam_date'))
        if (exam - today).days > MAX_PLANNING_DAYS:
            raise ValueError('Examination date exceeds the supported planning horizon')
        minutes = topic.get('estimated_minutes', 45)
        if isinstance(minutes, bool) or not isinstance(minutes, int) or not 1 <= minutes <= 240:
            raise ValueError('Estimated topic time must be 1–240 minutes')
        credits = _number(topic.get('credit_units', 1), 1, 10, 'credit_units')
        recurrence = _number(topic.get('historical_recurrence_percent', 0), 0, 100, 'historical_recurrence_percent')
        recurrence_source = str(topic.get('recurrence_source') or '').strip()[:240]
        if recurrence > 0 and not recurrence_source:
            raise ValueError('Provide a traceable source for any historical recurrence percentage; otherwise use zero.')
        max_credits = max(max_credits, credits)
        normalized.append({
            'id': topic_id, 'topic': title.strip(), 'course_code': course_code,
            'course_name': course_name, 'exam_date': exam,
            'estimated_minutes': minutes, 'credit_units': credits,
            'difficulty': topic.get('difficulty', 3),
            'mastery_percent': topic.get('mastery_percent'),
            'historical_recurrence_percent': recurrence, 'recurrence_source': recurrence_source,
            'revision_overdue': topic.get('revision_overdue') is True,
        })
    if len({x['id'] for x in normalized}) != len(normalized):
        raise ValueError('Topic identifiers must be unique')

    scored = []
    for topic in normalized:
        score, components = score_topic(topic, today=today, max_credit_units=max_credits)
        scored.append({**topic, 'priority_score': score, 'priority_components': components})

    daily_capacity = int(daily_available_minutes * (100 - buffer_percent) / 100)
    # Do not manufacture available time to satisfy a minimum block duration.
    last_exam = max(x['exam_date'] for x in scored)
    days = []
    cursor = today
    while cursor < last_exam:
        if cursor not in unavailable:
            capacity = int(overrides.get(cursor, daily_available_minutes) * (100 - buffer_percent) / 100)
            days.append({'date': cursor, 'capacity': capacity, 'remaining': capacity, 'assigned': 0, 'blocks': []})
        cursor += timedelta(days=1)
    total_required = sum(x['estimated_minutes'] for x in scored)
    scheduled_total = 0
    unscheduled = []
    blocks = []
    # Earlier exam deadlines are scheduled first; within a deadline, higher priority wins.
    for topic in sorted(scored, key=lambda x: (x['exam_date'], -x['priority_score'], x['id'])):
        if topic['exam_date'] <= today:
            unscheduled.append({'topic_id': topic['id'], 'topic': topic['topic'],
                                'remaining_minutes': topic['estimated_minutes'],
                                'reason': 'The recorded examination date has passed or is today.'})
            continue
        remaining = topic['estimated_minutes']
        while remaining >= MIN_BLOCK_MINUTES:
            chunk = min(MAX_BLOCK_MINUTES, remaining)
            candidates = [d for d in days if d['date'] < topic['exam_date'] and d['remaining'] >= MIN_BLOCK_MINUTES]
            if not candidates:
                break
            def allocation(day):
                amount = min(chunk, day['remaining'])
                tail = remaining - amount
                if 0 < tail < MIN_BLOCK_MINUTES and remaining >= 2 * MIN_BLOCK_MINUTES:
                    amount = min(amount, remaining - MIN_BLOCK_MINUTES)
                return amount
            # Prefer a complete topic or a usable tail. Then spread work by
            # relative daily load; no day may exceed its confirmed capacity.
            chosen = min(candidates, key=lambda d: (
                0 < remaining - allocation(d) < MIN_BLOCK_MINUTES,
                d['assigned'] / max(1, d['capacity']),
                -allocation(d), d['date']))
            allocated = allocation(chosen)
            if allocated < MIN_BLOCK_MINUTES:
                break
            block = {
                'block_key': f"{topic['id']}:{chosen['date'].isoformat()}:{len(chosen['blocks'])+1}",
                'topic_id': topic['id'], 'topic': topic['topic'],
                'course_code': topic['course_code'], 'course_name': topic['course_name'],
                'exam_date': topic['exam_date'].isoformat(),
                'scheduled_date': chosen['date'].isoformat(),
                'minutes': allocated, 'priority_score': topic['priority_score'],
                'status': 'pending',
            }
            chosen['blocks'].append(block); chosen['remaining'] -= allocated
            chosen['assigned'] += allocated; blocks.append(block)
            scheduled_total += allocated; remaining -= allocated
        if remaining:
            unscheduled.append({'topic_id': topic['id'], 'topic': topic['topic'],
                                'remaining_minutes': remaining,
                                'reason': ('Remaining work is shorter than the minimum study block.' if remaining < MIN_BLOCK_MINUTES else 'Available study capacity before this examination is insufficient.')})

    schedule = []
    for day in days:
        if day['blocks']:
            schedule.append({'date': day['date'].isoformat(), 'total_minutes': day['assigned'],
                             'blocks': sorted(day['blocks'], key=lambda b: (-b['priority_score'], b['topic_id']))})
    return {
        'algorithm_version': ALGORITHM_VERSION,
        'priority_weights': dict(PRIORITY_WEIGHTS),
        'daily_available_minutes': daily_available_minutes,
        'buffer_percent': buffer_percent,
        'effective_daily_capacity_minutes': daily_capacity,
        'available_minutes_by_date': {d.isoformat(): n for d, n in sorted(overrides.items())},
        'unavailable_dates': [d.isoformat() for d in sorted(unavailable)],
        'capacity_by_date': [{'date': d['date'].isoformat(), 'capacity_minutes': d['capacity'], 'scheduled_minutes': d['assigned']} for d in days],
        'total_required_minutes': total_required,
        'scheduled_minutes': scheduled_total,
        'shortfall_minutes': max(0, total_required - scheduled_total),
        'topics': [{k: (v.isoformat() if isinstance(v, date) else v) for k, v in x.items()} for x in scored],
        'schedule': schedule,
        'course_summary': [
            {'course_code': code, 'exam_date': exam.isoformat(),
             'required_minutes': sum(t['estimated_minutes'] for t in scored if t['course_code'] == code and t['exam_date'] == exam),
             'scheduled_minutes': sum(b['minutes'] for b in blocks if b['course_code'] == code and b['exam_date'] == exam.isoformat())}
            for code, exam in sorted({(t['course_code'], t['exam_date']) for t in scored})
        ],
        'unscheduled': unscheduled,
        'notes': [
            'Priority scores are planning aids, not predictions of examination questions or grades.',
            'Daily capacity is the student-confirmed time remaining after other commitments.',
            'The plan assigns dates and durations, not exact clock times.',
            'Unknown mastery is retained as unknown and scored using a neutral gap, not an invented grade.',
            'Historical recurrence is used only when the student supplies a traceable value; otherwise use zero.',
            'Any shortfall is reported rather than silently compressing the plan.',
        ],
    }


def default_30_day_tasks():
    phases = [
        (1, 7, 'Build consistency', 'Choose one realistic study objective and establish a repeatable routine.'),
        (8, 14, 'Practise retrieval', 'Use active recall instead of relying only on rereading.'),
        (15, 21, 'Correct weak areas', 'Review difficult topics and learn from mistakes.'),
        (22, 29, 'Consolidate learning', 'Revisit earlier topics and practise explaining them.'),
        (30, 30, 'Reflect and reset', 'Review what improved and choose a sustainable next step.'),
    ]
    result = []
    for day in range(1, 31):
        phase = next(p for p in phases if p[0] <= day <= p[1])
        result.append({
            'day': day, 'phase': phase[2], 'focus': phase[3],
            'tasks': [
                {'id': 'study_25', 'title': 'Complete one focused 25-minute study session', 'kind': 'study_session', 'min_minutes': 25, 'evidence': 'app_recorded'},
                {'id': 'recall_1', 'title': 'Complete one active-recall attempt', 'kind': 'recall_attempt', 'min_count': 1, 'evidence': 'app_recorded'},
                {'id': 'reflection', 'title': 'Record one thing you understood or need to revisit', 'kind': 'reflection', 'evidence': 'self_reported'},
            ],
        })
    return result


def evaluate_challenge_day(day_tasks, completed_ids, *, study_minutes=0, recall_count=0, reflection_done=False, daily_completion_minimum=2):
    if not isinstance(completed_ids, (list, tuple, set)):
        raise ValueError('Completed task identifiers must be a list')
    requested = {str(x) for x in completed_ids}
    known = {str(x['id']) for x in day_tasks}
    if requested - known:
        raise ValueError('Unknown challenge task')
    statuses = []
    points = 0
    app_recorded = 0
    self_reported = 0
    for task in day_tasks:
        tid = task['id']; kind = task['kind']; done = False; evidence = 'none'
        if tid in requested:
            if kind == 'study_session' and int(study_minutes) >= int(task.get('min_minutes', 25)):
                done = True; evidence = 'app_recorded'
            elif kind == 'recall_attempt' and int(recall_count) >= int(task.get('min_count', 1)):
                done = True; evidence = 'app_recorded'
            elif kind == 'reflection' and reflection_done:
                done = True; evidence = 'self_reported'
        if done:
            points += 1
            if evidence == 'app_recorded': app_recorded += 1
            else: self_reported += 1
        statuses.append({'id': tid, 'title': task['title'], 'kind': kind, 'completed': done, 'evidence': evidence})
    minimum=max(1,min(len(day_tasks),int(daily_completion_minimum)))
    return {'tasks': statuses, 'points': points, 'app_recorded_tasks': app_recorded,
            'self_reported_tasks': self_reported, 'day_completed': points >= minimum}


def challenge_award_status(completed_days, *, duration_days=30, threshold_percent=80, ended=False):
    if isinstance(completed_days, bool) or not isinstance(completed_days, int) or not 0 <= completed_days <= duration_days:
        raise ValueError('Invalid completed day count')
    threshold = ceil(duration_days * threshold_percent / 100)
    if not ended:
        return {'status': 'in_progress', 'completed_days': completed_days,
                'required_days': threshold, 'eligible': False}
    eligible = completed_days >= threshold
    return {'status': 'completed' if eligible else 'not_completed',
            'completed_days': completed_days, 'required_days': threshold, 'eligible': eligible}


def next_review_interval(rating, previous_interval=0, correct_streak=0):
    if rating not in {'Again', 'Hard', 'Good', 'Easy'}:
        raise ValueError('Unknown recall rating')
    previous = max(0, int(previous_interval or 0))
    streak = max(0, int(correct_streak or 0))
    if rating == 'Again': return 1, 0
    if rating == 'Hard': return min(60, max(2, round((previous or 2) * 1.3))), streak + 1
    if rating == 'Good': return min(60, max(4, round((previous or 2) * 2.0))), streak + 1
    return min(60, max(7, round((previous or 3) * 2.5))), streak + 1
