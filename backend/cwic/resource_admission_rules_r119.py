"""Pure conservative optional external response-byte reservation arithmetic."""
HOURLY_BYTES=64*1024*1024

def next_reservation(old_window,used,window,amount,ceiling=HOURLY_BYTES):
    if any(type(v) is not int or v<0 for v in (old_window,used,window,amount,ceiling)) or not 1<=amount<=ceiling:
        raise ValueError('Invalid bandwidth reservation')
    if window<old_window:raise ValueError('Bandwidth clock regressed')
    total=(used if window==old_window else 0)+amount
    if total>ceiling:raise ValueError('Shared optional response bandwidth exhausted')
    return total
