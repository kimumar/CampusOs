"""Private, hash-bound local debug LAN plan. Never handles production origins.
The live coordinator applies this only after a verified source/database commit
and while the owned maintenance guard is held and no backend listener exists.
"""
import argparse, copy, hashlib, ipaddress, json, os, sys, tempfile
from pathlib import Path
from production_transaction_m08 import durable_replace
from verify_target05612 import _unsafe, _no_duplicate_pairs

NETWORKS = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))


def private_ipv4(value):
    ip = ipaddress.IPv4Address(value)
    if str(ip) != value or not any(ip in net for net in NETWORKS):
        raise ValueError('Private RFC1918 IPv4 required')
    return str(ip)


def local_origin(ip):
    return 'http://' + private_ipv4(ip) + ':8000'


def select_ip(rows, old, requested=''):
    # PowerShell enumerates only Up, physical, Preferred, non-SkipAsSource rows.
    eligible = {}
    for row in rows:
        try: ip = private_ipv4(row['ip'])
        except (ValueError, TypeError, KeyError): continue
        metric = row['metric']
        if type(metric) is not int or metric < 0: raise ValueError('Invalid route metric')
        eligible[ip] = min(metric, eligible.get(ip, metric))
    if requested:
        if requested not in eligible: raise ValueError('Requested address is not currently assigned to an eligible adapter')
        return requested
    if not eligible: raise ValueError('No current private IPv4 on an active physical adapter')
    best = min(eligible.values())
    tied = sorted(ip for ip, metric in eligible.items() if metric == best)
    if old in tied: return old
    if len(tied) != 1: raise ValueError('Several equally preferred physical LAN addresses; cannot identify phone-facing network')
    return tied[0]


def planned_profile(original, old, new):
    old, new = private_ipv4(old), private_ipv4(new)
    profile = copy.deepcopy(original)
    env = profile['env']
    if str(env.get('DJANGO_DEBUG')).lower() not in ('1','true') or str(env.get('CAMPUS_WALK_PRODUCTION_SECURITY','')).lower() in ('1','true'):
        raise ValueError('Local debug profile only')
    hosts = [h.strip() for h in str(env.get('DJANGO_ALLOWED_HOSTS','')).split(',') if h.strip()]
    if env.get('CW_PHONE_FACING_LAN_IP') != old or old not in hosts or '*' in hosts:
        raise ValueError('Old managed LAN identity not verified')
    if old != new:
        hosts = list(dict.fromkeys([new if h == old else h for h in hosts] + ['127.0.0.1','localhost']))
        env['DJANGO_ALLOWED_HOSTS'] = ','.join(hosts)
        env['CW_PHONE_FACING_LAN_IP'] = new
    return profile


def digest(data): return hashlib.sha256(data).hexdigest()

def regular(path):
    p = Path(path)
    if not p.is_file() or any(_unsafe(q.lstat()) for q in (p,*p.parents)):
        raise ValueError('Unsafe private LAN file')
    return p


def json_bytes(data): return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)+'\n').encode('utf-8')

def decode(data): return json.loads(data.decode('utf-8-sig'), object_pairs_hook=_no_duplicate_pairs)

def write_new(path, data):
    with Path(path).open('xb') as f: f.write(data); f.flush(); os.fsync(f.fileno())


def plan(profile, run, old, new, expected):
    profile = regular(profile); run = Path(run)
    original = profile.read_bytes()
    if digest(original) != expected: raise ValueError('Original managed profile drift')
    obj = decode(original); result = planned_profile(obj,old,new)
    candidate = original if obj == result else json_bytes(result)
    write_new(run/'lan-original.private.json',original)
    write_new(run/'lan-candidate.private.json',candidate)
    record = {'schema':1,'profile':str(profile.resolve()),'old_ip':old,'new_ip':new,'original_sha256':digest(original),'candidate_sha256':digest(candidate)}
    write_new(run/'lan-plan.json',json_bytes(record))
    return record


def check(profile, run, expected_plan, selected, *, require_original=False):
    profile = regular(profile); run = Path(run)
    raw = regular(run/'lan-plan.json').read_bytes()
    if digest(raw) != expected_plan: raise ValueError('LAN plan drift')
    row = decode(raw)
    if row.get('schema') != 1 or Path(row['profile']).resolve() != profile.resolve() or row['new_ip'] != selected:
        raise ValueError('LAN plan identity mismatch')
    original = regular(run/'lan-original.private.json').read_bytes()
    candidate = regular(run/'lan-candidate.private.json').read_bytes()
    if digest(original)!=row['original_sha256'] or digest(candidate)!=row['candidate_sha256'] or planned_profile(decode(original),row['old_ip'],selected)!=decode(candidate):
        raise ValueError('LAN plan content drift')
    actual = digest(profile.read_bytes())
    if actual not in ({row['original_sha256']} if require_original else {row['original_sha256'],row['candidate_sha256']}):
        raise ValueError('Live managed profile drift')
    return row


def replace_profile(source, destination):
    if os.name != 'nt':
        durable_replace(source,destination); return
    # ReplaceFile preserves the destination's ACL; no ignore-merge-errors flag.
    import ctypes
    from ctypes import wintypes as w
    replace = ctypes.WinDLL('kernel32',use_last_error=True).ReplaceFileW
    replace.argtypes=[w.LPCWSTR,w.LPCWSTR,w.LPCWSTR,w.DWORD,w.LPVOID,w.LPVOID];replace.restype=w.BOOL
    if not replace(str(destination),str(source),None,0,None,None):
        raise ctypes.WinError(ctypes.get_last_error())


def apply(profile, run, expected_plan, selected):
    row = check(profile,run,expected_plan,selected)
    profile,run = Path(profile),Path(run)
    if digest(profile.read_bytes()) == row['candidate_sha256']: return row
    # Private same-volume temporary file; do not copy over an existing profile.
    fd, name = tempfile.mkstemp(prefix='lan-profile-',dir=run)
    try:
        with os.fdopen(fd,'wb') as out:
            out.write((run/'lan-candidate.private.json').read_bytes());out.flush();os.fsync(out.fileno())
        check(profile,run,expected_plan,selected,require_original=True)
        if digest(Path(name).read_bytes()) != row['candidate_sha256']: raise ValueError('Prepared profile drift')
        replace_profile(name,profile)
        if digest(profile.read_bytes()) != row['candidate_sha256']: raise ValueError('Replacement profile verification failed')
    finally:
        if os.path.exists(name): os.unlink(name)
    return row


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('action',choices=['select','plan','check','apply']);p.add_argument('--profile');p.add_argument('--run');p.add_argument('--old');p.add_argument('--new');p.add_argument('--expected');p.add_argument('--requested',default='');p.add_argument('--require-original',action='store_true');a=p.parse_args()
    try:
        if a.action=='select': print(select_ip(json.load(sys.stdin),a.old,a.requested));return 0
        if a.action=='plan': row=plan(a.profile,a.run,a.old,a.new,a.expected)
        elif a.action=='check': row=check(a.profile,a.run,a.expected,a.new,require_original=a.require_original)
        else: row=apply(a.profile,a.run,a.expected,a.new)
        print(json.dumps(row));return 0
    except (ValueError,OSError,TypeError,KeyError,RuntimeError):
        print('AUTOLAN FAILED: invalid, ambiguous or changed private LAN evidence; no unverified profile accepted.',file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
