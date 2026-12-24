"""Explicit Academic Brain metadata snapshots. Never accept original study material.
Each named slot is an independently versioned value; empty content is an explicit
clear, not an inferred delete. Active derived planning output remains local; a separate redacted schedule may be explicitly shared.
"""
import hashlib
import json
import re
from datetime import date, datetime, timedelta, timezone

SLOTS = ('brain_links', 'brain_horizon_settings_r91', 'brain_interventions_r90', 'coach_settings', 'notification_preferences', 'brain_saved_plan_r123', 'private_deletion_r273')
MAX_BYTES = 64 * 1024
MAX_REVISION = 2**63 - 1


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('Invalid integer')
    return value


def ident(value, limit=240):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 for c in value) or value.lower().startswith('data:'):
        raise ValueError('Invalid metadata identity')
    return value


def instant(value):
    if not isinstance(value, str) or len(value) > 48:
        raise ValueError('Invalid date')
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        raise ValueError('Invalid date') from None
    if result.utcoffset() is None:
        raise ValueError('Timezone required')
    return result.astimezone(timezone.utc)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')).hexdigest()


def validate(slot, value, now):
    if slot not in SLOTS or not isinstance(value, dict):
        raise ValueError('Unknown Brain metadata slot')
    if len(json.dumps(value, ensure_ascii=True, allow_nan=False).encode('ascii')) > MAX_BYTES:
        raise ValueError('Metadata too large')
    if slot == 'private_deletion_r273':
        if set(value)-{'record_digests','clear_id'} or 'record_digests' not in value:
            raise ValueError('Only deletion metadata is permitted')
        ids=value['record_digests']
        # Fit inside the existing snapshot byte budget without eviction.
        if not isinstance(ids,list) or len(ids)>900 or any(not isinstance(x,str) or not re.fullmatch(r'[0-9a-f]{64}',x) for x in ids) or len(set(ids))!=len(ids):
            raise ValueError('Invalid private deletion witness')
        epoch=value.get('clear_id')
        if 'clear_id' in value and (not isinstance(epoch,str) or not re.fullmatch(r'[0-9a-fA-F-]{36}',epoch)):
            raise ValueError('Invalid clear epoch')
        return {'record_digests':sorted(ids),**({'clear_id':epoch} if epoch is not None else {})}
    if slot == 'brain_links':
        if set(value) != {'links'} or not isinstance(value['links'], list) or len(value['links']) > 200:
            raise ValueError('Invalid prerequisite graph')
        edges = set()
        graph = {}
        for row in value['links']:
            if not isinstance(row, dict) or set(row) != {'from', 'to', 'confirmed'} or row['confirmed'] is not True:
                raise ValueError('Only confirmed prerequisite metadata')
            a, b = ident(row['from']), ident(row['to'])
            if a != a.strip() or b != b.strip():
                raise ValueError('Unnormalized prerequisite identity')
            if a == b or (a, b) in edges:
                raise ValueError('Duplicate or self prerequisite')
            edges.add((a, b)); graph.setdefault(a, set()).add(b)
        # Iterative search avoids recursion and bounds cost by the 200-edge cap.
        for a, b in edges:
            pending, seen = [b], set()
            while pending:
                node = pending.pop()
                if node == a:
                    raise ValueError('Cyclic prerequisite graph')
                if node not in seen:
                    seen.add(node); pending.extend(graph.get(node, ()))
        return {'links': [{'from': a, 'to': b, 'confirmed': True} for a, b in sorted(edges)]}
    if slot == 'brain_horizon_settings_r91':
        if set(value) != {'overrides'} or not isinstance(value['overrides'], dict) or len(value['overrides']) > 14:
            raise ValueError('Invalid planning availability')
        result = {}
        for day, minutes in value['overrides'].items():
            if not isinstance(day, str) or len(day) != 10:
                raise ValueError('Invalid availability date')
            parsed = date.fromisoformat(day)
            if parsed.isoformat() != day or parsed > now.date() + timedelta(days=15):
                raise ValueError('Availability outside planning horizon')
            integer(minutes, 0, 240)
            if 0 < minutes < 15:
                raise ValueError('Study blocks must be at least 15 minutes')
            result[day] = minutes
        return {'overrides': result}
    if slot == 'brain_saved_plan_r123':
        if not value:return {}
        if set(value)!={'generated_at','days'} or not isinstance(value['days'],list) or not 1<=len(value['days'])<=14:
            raise ValueError('Invalid schedule snapshot')
        generated=instant(value['generated_at'])
        if generated>now+timedelta(minutes=5):raise ValueError('Future schedule generation')
        previous=None
        for row in value['days']:
            if not isinstance(row,dict) or set(row)!={'date','capacity_minutes','blocks'} or not isinstance(row['date'],str) or not isinstance(row['blocks'],list) or len(row['blocks'])>16:
                raise ValueError('Invalid snapshot day')
            day=date.fromisoformat(row['date'])
            if day.isoformat()!=row['date'] or (previous is not None and day<=previous) or not generated.date()-timedelta(days=1)<=day<=generated.date()+timedelta(days=14):
                raise ValueError('Invalid snapshot date')
            previous=day;capacity=integer(row['capacity_minutes'],0,240);last=total=0
            for block in row['blocks']:
                if not isinstance(block,dict) or set(block)!={'start_minute','end_minute'}:raise ValueError('Only numeric time windows allowed')
                start=integer(block['start_minute'],0,1439);end=integer(block['end_minute'],1,1440)
                if start<last or end-start<15:raise ValueError('Invalid or overlapping time window')
                total+=end-start;last=end
            if total>capacity:raise ValueError('Snapshot exceeds daily capacity')
        return dict(value)
    if slot == 'notification_preferences':
        if set(value)!={'adaptive','gentle','quiet_start','quiet_end'} or any(type(value[k]) is not bool for k in ('adaptive','gentle')):
            raise ValueError('Invalid reminder preferences')
        if integer(value['quiet_start'],0,1439)==integer(value['quiet_end'],0,1439):raise ValueError('Invalid quiet hours')
        return dict(value)
    if slot == 'coach_settings':
        if not value:return {}
        if set(value) != {'minutes','available_start','available_end','commitment_start','commitment_end'}:
            raise ValueError('Invalid coach preferences')
        integer(value['minutes'],15,240)
        start=integer(value['available_start'],0,1439); end=integer(value['available_end'],1,1440)
        if end-start<15:raise ValueError('Invalid available interval')
        cs,ce=value['commitment_start'],value['commitment_end']
        if (cs is None)!=(ce is None):raise ValueError('Incomplete commitment')
        if cs is not None and integer(cs,0,1439)>=integer(ce,1,1440):raise ValueError('Invalid commitment')
        return dict(value)
    if set(value) != {'entries'} or not isinstance(value['entries'], list) or len(value['entries']) > 100:
        raise ValueError('Invalid intervention history')
    required = {'id','course_id','minutes','created_at','status','baseline_minutes','baseline_days'}
    feedback = {'feedback_at','observed_minutes','observation_complete'}
    result, seen, pending = [], set(), set()
    for row in value['entries']:
        if not isinstance(row, dict) or not required <= set(row) or set(row) - required - feedback - {'routine','baseline_actions','observed_actions'}:
            raise ValueError('Invalid intervention fields')
        rid, course = ident(row['id'], 100), ident(row['course_id'], 100)
        start = instant(row['created_at']); days = integer(row['baseline_days'], 1, 7)
        if rid in seen or start > now + timedelta(minutes=5) or type(row['minutes']) is not int or row['minutes'] not in (15,25,40):
            raise ValueError('Invalid intervention identity, time or duration')
        seen.add(rid); integer(row['baseline_minutes'], 0, days * 1440)
        routine = row.get('routine', 'duration')
        if routine not in ('duration','retrieval','practice'):
            raise ValueError('Invalid intervention routine')
        extra = set() if routine == 'duration' else {'routine','baseline_actions'}
        if routine != 'duration': integer(row.get('baseline_actions'), 0, 10000)
        if routine == 'duration' and 'routine' in row: extra = {'routine'}
        status = row['status']
        if status == 'pending':
            if set(row) != required | extra or course in pending:
                raise ValueError('Conflicting pending intervention')
            pending.add(course)
        elif status in ('helpful','not_helpful','skipped'):
            if set(row) != required | feedback | extra | ({'observed_actions'} if routine != 'duration' else set()):
                raise ValueError('Missing feedback evidence')
            at = instant(row['feedback_at']); observed = integer(row['observed_minutes'], 0, days * 1440)
            if not start <= at <= now + timedelta(minutes=5) or type(row['observation_complete']) is not bool or (row['observation_complete'] and at < start + timedelta(days=days)) or (status != 'skipped' and row['observation_complete'] != (at >= start + timedelta(days=days))):
                raise ValueError('Invalid feedback chronology')
            if status != 'skipped' and not observed:
                raise ValueError('Recorded observation required')
            if routine != 'duration':
                actions = integer(row.get('observed_actions'), 0, 10000)
                if status != 'skipped' and (not actions or not row['observation_complete']):
                    raise ValueError('Completed method trial requires action evidence')
        else:
            raise ValueError('Invalid intervention status')
        result.append(dict(row))
    if len(pending) > 10:
        raise ValueError('Too many pending interventions')
    return {'entries': sorted(result, key=lambda r: r['id'])}


def decision(current_revision, current_value, expected_revision, expected_digest, value):
    integer(current_revision, 0, MAX_REVISION); integer(expected_revision, 0, MAX_REVISION)
    if expected_revision > current_revision or (expected_revision == current_revision and current_revision and expected_digest != digest(current_value)):
        return 'conflict'
    if current_revision and current_value == value:
        return 'accepted'
    if expected_revision != current_revision or expected_digest != (digest(current_value) if current_revision else None):
        return 'conflict'
    return 'write'


# Privacy deletion evidence stays in the existing account-owned snapshot row.
# Use an account-scoped digest of the stable identity, never the removed row.
DELETION_SLOTS = {'brain_links': 'links', 'brain_interventions_r90': 'entries'}
MAX_DELETION_WITNESSES = 1024

def deletion_id(owner, slot, row):
    identity = [row['from'], row['to']] if slot == 'brain_links' else [row['id']]
    return digest([str(owner), slot, identity])

def snapshot_parts(slot, snapshot, now):
    if not isinstance(snapshot, dict):raise ValueError('Invalid snapshot')
    data = dict(snapshot)
    witnesses = data.pop('_deleted_identity_digests', [])
    if not isinstance(witnesses, list) or len(witnesses)>MAX_DELETION_WITNESSES or any(not isinstance(x,str) or len(x)!=64 or any(c not in '0123456789abcdef' for c in x) for x in witnesses) or witnesses!=sorted(set(witnesses)) or (witnesses and slot not in DELETION_SLOTS):
        raise ValueError('Invalid deletion witnesses')
    value = validate(slot, data, now)
    if value != data:raise ValueError('Noncanonical snapshot')
    return value, witnesses

def validate_deletion_witnesses(slot, witnesses):
    if (not isinstance(witnesses,list) or len(witnesses)>MAX_DELETION_WITNESSES
        or any(not isinstance(x,str) or len(x)!=64 or any(c not in '0123456789abcdef' for c in x) for x in witnesses)
        or len(set(witnesses))!=len(witnesses) or (witnesses and slot not in DELETION_SLOTS)):
        raise ValueError('Invalid deletion witnesses')
    return sorted(witnesses)


def deletion_preserving_snapshot(owner, slot, current, incoming, now, client_witnesses=None):
    supplied=validate_deletion_witnesses(slot, [] if client_witnesses is None else client_witnesses)
    if slot == 'private_deletion_r273':
        old=validate(slot,current,now) if current is not None else {'record_digests':[]}
        new=validate(slot,incoming,now)
        if old.get('clear_id') and new.get('clear_id') and old['clear_id']!=new['clear_id']:
            raise ValueError('Divergent clear epochs require assisted review')
        epoch=old.get('clear_id') or new.get('clear_id')
        return validate(slot,{'record_digests':sorted(set(old['record_digests'])|set(new['record_digests'])),**({'clear_id':epoch} if epoch else {})},now)
    if slot not in DELETION_SLOTS:return incoming
    field=DELETION_SLOTS[slot]
    old, witnesses = snapshot_parts(slot,current,now) if current is not None else ({field:[]},[])
    old_ids={deletion_id(owner,slot,r) for r in old[field]}
    new_ids={deletion_id(owner,slot,r) for r in incoming[field]}
    if new_ids.intersection(set(witnesses)|set(supplied)):raise ValueError('Deleted preference cannot be restored from a stale snapshot')
    removed=sorted(set(witnesses)|set(supplied)|(old_ids-new_ids))
    if len(removed)>MAX_DELETION_WITNESSES:raise ValueError('Deletion witness capacity requires review')
    result={**incoming, **({'_deleted_identity_digests':removed} if removed else {})}
    if len(json.dumps(result,ensure_ascii=True,allow_nan=False).encode('ascii'))>MAX_BYTES:raise ValueError('Deletion witness capacity requires review')
    return result
