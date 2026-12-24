"""Aggregate progress CAS. Never combine incompatible device snapshots."""


def counts(value):
    if not isinstance(value, dict) or set(value) != {'assigned', 'completed'}:
        raise ValueError('Invalid progress counts')
    assigned, completed = value['assigned'], value['completed']
    if type(assigned) is not int or type(completed) is not int or not 0 <= completed <= assigned <= 3:
        raise ValueError('Invalid progress counts')
    return assigned, completed


def action(current, expected, desired):
    # Replays, including a lost response after commit, never create a new write.
    if current == desired:
        return 'unchanged'
    if current == expected:
        return 'write'
    return 'conflict'
