"""Account preferences: UTC minute ranges, half-open, wrap at midnight."""
from .feature_catalogue056 import NOTIFICATIONS as CATEGORIES
def validate_preferences(data):
    if not hasattr(data,'get'):raise ValueError('Invalid preferences')
    categories=data.get('categories');start=data.get('quiet_start_utc');end=data.get('quiet_end_utc');enabled=data.get('remote_enabled')
    if not isinstance(categories,list) or any(type(c) is not str or c not in CATEGORIES for c in categories) or len(set(categories))!=len(categories):raise ValueError('Invalid categories')
    if type(enabled) is not bool or ((start is None)!=(end is None)):raise ValueError('Invalid quiet hours')
    if start is not None and (type(start) is not int or type(end) is not int or not 0<=start<1440 or not 0<=end<1440 or start==end):raise ValueError('Invalid quiet hours')
    return dict(categories=sorted(categories),quiet_start_utc=start,quiet_end_utc=end,remote_enabled=enabled)
def permits(preferences,category,minute):
    if category not in CATEGORIES or type(minute) is not int or not 0<=minute<1440:return False
    if not preferences['remote_enabled'] or category not in preferences['categories']:return False
    start,end=preferences['quiet_start_utc'],preferences['quiet_end_utc']
    if start is None:return True
    return not (start<=minute<end if start<end else minute>=start or minute<end)
DEFAULT={'categories':sorted(CATEGORIES),'quiet_start_utc':None,'quiet_end_utc':None,'remote_enabled':True}
