"""Pure, bounded safety rules. Never retain arbitrary telemetry payloads."""
import math

UPDATE_WRITES = frozenset({'/api/v1/auth/academic-progress/'})

def effective_minimum(config, verified_build):
    minimum = config['minimum_build']
    return minimum if type(verified_build) is int and 0 < minimum <= verified_build else 0

def blocks_update(path, method, config, build, verified_build):
    if path not in UPDATE_WRITES or method not in ('POST','PUT','PATCH'):
        return False
    from .r12_rules import update_state
    return update_state({**config,'minimum_build':effective_minimum(config,verified_build)},build)=='required'

TOOLS = ('gitleaks','k6','zap','migration')
BUCKETS_MS = (50,100,250,500,1000,1500,3000,10000)

def metric_values(count, elapsed_ms, status):
    if type(count) is not int or count < 0 or not isinstance(elapsed_ms,(float,int)) or not math.isfinite(elapsed_ms) or elapsed_ms<0 or type(status) is not int or not 100<=status<=599:
        raise ValueError('Invalid metric')
    return tuple(int(elapsed_ms<=n) for n in BUCKETS_MS),status//100

def telemetry_envelope(event):
    # Deny by default: no URL, raw path, exception, stack, identifiers, request,
    # headers, locals, breadcrumbs, user, query, or attachments leave this boundary.
    if not isinstance(event,dict) or event.get('kind') not in ('request_error','worker_error','startup_error'):
        raise ValueError('Unknown telemetry category')
    return {'kind':event['kind'],'severity':'error'}

def budget_allows(amount_kobo, approved_kobo=0):
    return type(amount_kobo) is int and type(approved_kobo) is int and 0<=amount_kobo<=approved_kobo<=500000
