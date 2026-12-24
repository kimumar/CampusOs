"""Opt-in bounded delivery of an already screened turn, never raw model tokens.
No separate request, quota, session, or transcript. A terminal frame is required.
"""
import hashlib
import json

CONTENT_TYPE = 'application/x-ndjson'
HEADER = 'X-CW-Chat-Delivery'
VERSION = 'verified-turn-v1'
MAX_BYTES = 256 * 1024
MAX_ANSWER = 5000
CHUNK = 384


def frames(result):
    """Return a bounded immutable delivery, or None for non-answer JSON results.

    This is a transport integrity check, not academic truth certification.
    The original result retains every existing verification and entitlement label.
    """
    if not isinstance(result, dict):
        raise ValueError('Invalid chat result')
    if 'answer' not in result:
        return None  # e.g. existing reuse receipt, never synthesize an answer
    answer = result['answer']
    if not isinstance(answer, str) or not 1 <= len(answer) <= MAX_ANSWER:
        raise ValueError('Invalid chat answer')
    if type(result.get('generated')) is not bool or (result['generated'] and result.get('verified') is not False):
        raise ValueError('Invalid answer verification state')
    if result['generated']:
        from .generation_safety_r128 import instruction_boundary
        instruction_boundary(answer)
        if any(k in result for k in ('local_action','confirmation','tool','tool_call','tool_calls')):
            raise ValueError('Generated result cannot authorize an action')
    metadata = {k: v for k, v in result.items() if k != 'answer'}
    pieces = [answer[i:i+CHUNK] for i in range(0, len(answer), CHUNK)]
    objects = [{'kind': 'part', 'seq': i, 'text': part} for i, part in enumerate(pieces)]
    objects.append({'kind': 'final', 'seq': len(pieces), 'sha256': hashlib.sha256(answer.encode('utf-8')).hexdigest(), 'result': metadata})
    rows = tuple((json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(',', ':'))+'\n').encode('utf-8') for row in objects)
    if sum(map(len, rows)) > MAX_BYTES:
        raise ValueError('Chat delivery too large')
    return rows


def delivery(request, result, authorize, json_response):
    """The existing view owns auth, rate limits and turn verification.

    Prepare all frames before sending headers; check authorization once more
    before returning the bounded stream. Clients must recheck current authority
    and evidence before displaying or persisting the reconstructed result.
    """
    if not authorize():
        raise PermissionError('Chat access changed')
    if isinstance(result,dict) and result.get('generated') is True:
        from .generation_safety_r128 import instruction_boundary
        instruction_boundary(result.get('answer'))
        if any(k in result for k in ('local_action','confirmation','tool','tool_call','tool_calls')):raise ValueError('Generated result cannot authorize an action')
    if request.headers.get(HEADER) != VERSION:
        return json_response(result)
    rows = frames(result)
    if rows is None:
        return json_response(result)
    if not authorize():
        raise PermissionError('Chat access changed')
    from django.http import StreamingHttpResponse
    def authorized_rows():
        # Streaming may start after the view/middleware returned. Never release
        # a completed turn or receipt after a detected revocation.
        if not authorize():return
        for row in rows:
            if not authorize():return
            yield row
    response = StreamingHttpResponse(authorized_rows(), content_type=CONTENT_TYPE+'; charset=utf-8')
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    response['X-Accel-Buffering'] = 'no'
    response['Vary'] = HEADER
    return response
