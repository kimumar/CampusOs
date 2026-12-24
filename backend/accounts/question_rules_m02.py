"""Pure validation for institution-scoped question catalogue. No provider scraping."""
import re


def text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ValueError('Required bounded text')
    return value.strip()


def validate_question(raw):
    if not isinstance(raw, dict):
        raise ValueError('Question object required')
    options = raw.get('options')
    if not isinstance(options, list) or len(options) != 4:
        raise ValueError('Four options required')
    options = [text(x, 500) for x in options]
    if len({x.casefold() for x in options}) != 4:
        raise ValueError('Distinct options required')
    correct = raw.get('correct_index')
    if type(correct) is not int or not 0 <= correct < 4:
        raise ValueError('Invalid answer')
    digest = raw.get('permission_evidence_sha256')
    if not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest):
        raise ValueError('Permission evidence SHA-256 required')
    if raw.get('permission_confirmed') is not True:
        raise ValueError('Distribution and explanation permission must be reviewed')
    return dict(topic=text(raw.get('topic'),160), question=text(raw.get('question'),2000),
                options=options, correct_index=correct, explanation=text(raw.get('explanation'),2000),
                source=text(raw.get('source'),500), permission_evidence_sha256=digest,
                permission_note=text(raw.get('permission_note'),500))


def validate_answers(ids, answers):
    if not isinstance(ids, list) or not 1 <= len(ids) <= 10 or any(type(x) is not int or not 1 <= x <= 2**63-1 for x in ids) or len(set(ids)) != len(ids):
        raise ValueError('Select 1–10 distinct questions')
    if not isinstance(answers, dict) or any(k not in {str(x) for x in ids} or type(v) is not int or not 0 <= v < 4 for k,v in answers.items()):
        raise ValueError('Invalid answer map')
    return ids, answers
