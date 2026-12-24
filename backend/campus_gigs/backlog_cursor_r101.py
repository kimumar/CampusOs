"""Bounded, wrapping keyset scan. A cursor is progress, never evidence of review."""

def window_size(batch):
    if type(batch) is not int or not 1<=batch<=5000:raise ValueError('Invalid backlog batch')
    return min(10000,max(1000,2*batch))


def cursor_value(value):return value if type(value) is int and value>=0 else 0


def next_cursor(ids, limit):
    if type(limit) is not int or limit<1 or len(ids)>limit or any(type(x) is not int or x<=0 for x in ids) or list(ids)!=sorted(set(ids)):raise ValueError('Invalid scan window')
    # A short final page returns to the start. A full page continues after its last ID.
    return ids[-1] if len(ids)==limit else 0
