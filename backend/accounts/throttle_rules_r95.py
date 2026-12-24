"""Fixed-window auth counter identity: bounded lifetime, no raw account identifiers."""
import hashlib
import hmac
import math
from datetime import datetime, timezone


def bucket(secret, lane, now, duration):
    if not isinstance(lane, str) or not lane or not isinstance(secret, str) or not secret:
        raise ValueError('Invalid throttle identity')
    if type(duration) is not int or not 1 <= duration <= 86400 or not math.isfinite(now) or now < 0:
        raise ValueError('Invalid throttle window')
    start = int(now // duration) * duration
    end = start + duration
    digest = hmac.new(secret.encode(), f'{duration}:{start}:{lane}'.encode(), hashlib.sha256).hexdigest()
    return digest, datetime.fromtimestamp(end, timezone.utc), max(1, math.ceil(end-now))


def rolling_key(secret, lane, duration):
    if not isinstance(secret,str) or not secret or not isinstance(lane,str) or not lane or type(duration) is not int or not 1<=duration<=86400:
        raise ValueError('Invalid throttle identity')
    return hmac.new(secret.encode(), f'rolling:{duration}:{lane}'.encode(), hashlib.sha256).hexdigest()


def rolling(history, now, duration, limit):
    if not isinstance(history,list) or len(history)>10000 or not math.isfinite(now) or now<0 or type(duration) is not int or not 1<=duration<=86400 or type(limit) is not int or not 1<=limit<=10000:
        raise ValueError('Invalid rolling throttle state')
    if any(type(t) not in (int,float) or not math.isfinite(t) or t<0 for t in history):
        raise ValueError('Invalid throttle history')
    live=sorted(t for t in history if t>now-duration)
    if len(live)>=limit:
        return False,live,max(1,math.ceil(live[len(live)-limit]+duration-now))
    return True,sorted([*live,now]),max(1,duration)
