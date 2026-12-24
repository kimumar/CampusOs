"""Exact kobo fixed-asset rules; no database or network access."""
from datetime import datetime, timezone
from .finance_rules055m import money


def depreciation_target(cost, residual, life_days, available_at, cutoff):
    money(cost)
    if type(residual) is not int or not 0 <= residual < cost or type(life_days) is not int or not 1 <= life_days <= 36525:
        raise ValueError('Invalid residual value or useful life in days')
    if any(not isinstance(d, datetime) or d.utcoffset() is None for d in (available_at, cutoff)):
        raise ValueError('Timezone-aware dates required')
    elapsed = (cutoff.astimezone(timezone.utc) - available_at.astimezone(timezone.utc)).days
    if elapsed < 0:
        raise ValueError('Depreciation cannot precede availability for use')
    return (cost-residual)*min(elapsed, life_days)//life_days


def depreciation_lines(target, already_posted):
    if any(type(x) is not int or x < 0 for x in (target, already_posted)) or already_posted > target:
        raise ValueError('Invalid depreciation history; review required')
    delta = target - already_posted
    return [('depreciation_expense',delta,0),('accumulated_depreciation',0,delta)] if delta else []


def disposal_lines(cost, depreciation, proceeds):
    """Derecognize reviewed cost and accumulated depreciation; cash only if documented."""
    money(cost)
    if type(depreciation) is not int or not 0<=depreciation<=cost or type(proceeds) is not int or proceeds<0:
        raise ValueError('Invalid disposal figures')
    money(proceeds,signed=True)
    carrying=cost-depreciation
    lines=[('equipment_cost',0,cost)]
    if depreciation:lines.append(('accumulated_depreciation',depreciation,0))
    if proceeds:lines.append(('bank',proceeds,0))
    if proceeds<carrying:lines.append(('asset_disposal_loss',carrying-proceeds,0))
    if proceeds>carrying:lines.append(('asset_disposal_gain',0,proceeds-carrying))
    return lines
