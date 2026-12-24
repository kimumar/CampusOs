"""Bounded, deterministic study-plan preview. No student records or awards are written."""
from .academic_intelligence05611 import build_exam_rescue_plan


def preview(payload, *, today):
    if not isinstance(payload, dict):
        raise ValueError('Provide a planning request object.')
    topics = payload.get('topics')
    days = payload.get('unavailable_dates', [])
    if not isinstance(topics, list) or not 1 <= len(topics) <= 100:
        raise ValueError('Provide 1–100 topics.')
    if not isinstance(days, list) or len(days) > 366:
        raise ValueError('Too many unavailable dates.')
    clean = []
    for topic in topics:
        if not isinstance(topic, dict):
            raise ValueError('Invalid topic.')
        # No user-supplied recurrence evidence or artificial mastery is trusted.
        clean.append({key: topic[key] for key in ('id', 'topic', 'course_code', 'course_name', 'exam_date', 'estimated_minutes', 'credit_units', 'difficulty') if key in topic})
    return build_exam_rescue_plan(clean, daily_available_minutes=payload.get('daily_available_minutes'), today=today, unavailable_dates=days, available_minutes_by_date=payload.get('available_minutes_by_date', {}))
