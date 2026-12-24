"""Narrow structural gate for the two approved billing dependencies.
Flutter's enforced resolution is still required; this is not a lock generator.
"""
import re,sys
from pathlib import Path
REQUIRED={'in_app_purchase':'3.3.1','in_app_purchase_android':'0.5.5'}
def check(path):
    text=Path(path).read_text(encoding='utf-8')
    for name,version in REQUIRED.items():
        blocks=re.findall(r'^  '+re.escape(name)+r':\s*\n((?:^    [^\n]*\n?)*)',text,re.M)
        if len(blocks)!=1:raise ValueError('Missing or duplicate billing dependency: '+name)
        block=blocks[0]
        for pattern in (r'^    dependency: [\'\"]?direct main[\'\"]?$',r'^    source: hosted$',r'^    version: [\'\"]?'+re.escape(version)+r'[\'\"]?$',r'^      sha256: [\'\"]?[a-f0-9]{64}[\'\"]?$',r'^      url: [\'\"]?https://pub.dev[\'\"]?$'):
            if not re.search(pattern,block,re.M):raise ValueError('Unreviewed billing lock entry: '+name)
    return True
if __name__=='__main__':
    try:check(sys.argv[1]);print('Billing lock entries structurally verified; enforce Flutter resolution separately')
    except (ValueError,OSError,IndexError) as exc:print(str(exc),file=sys.stderr);raise SystemExit(2)
