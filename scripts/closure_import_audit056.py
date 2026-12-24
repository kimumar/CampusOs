"""Static backend local module-reference audit. Does not import or execute Django."""
import argparse,ast,importlib.util,json
from pathlib import Path
PACKAGES={'accounts','cwic','campus_gigs','campus_pulse','config'}

def inspect(root):
    root=Path(root);modules={}
    for package in sorted(PACKAGES):
        for p in sorted((root/package).rglob('*.py')):
            m='.'.join(p.relative_to(root).with_suffix('').parts).removesuffix('.__init__')
            modules[m]=(p,ast.parse(p.read_bytes(),filename=str(p)))
    findings=[];references=0
    for m,(p,tree) in modules.items():
        pkg=m if p.name=='__init__.py' else m.rpartition('.')[0]
        for n in ast.walk(tree):
            if isinstance(n,ast.Import):targets=[a.name for a in n.names]
            elif isinstance(n,ast.ImportFrom):
                try:targets=[importlib.util.resolve_name('.'*n.level+(n.module or ''),pkg) if n.level else n.module]
                except (ImportError,ValueError):targets=['<invalid-relative>']
            else:continue
            for target in targets:
                if not target:continue
                if target=='<invalid-relative>' or target.split('.')[0] in PACKAGES:
                    references+=1
                    if target not in modules:findings.append({'file':str(p.relative_to(root)),'line':n.lineno,'missing_module':target})
    return {'modules':len(modules),'references':references,'findings':findings,'runtime_verified':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('backend',type=Path);args=parser.parse_args()
    result=inspect(args.backend);print(json.dumps(result,indent=2));return 2 if result['findings'] or not result['modules'] else 0
if __name__=='__main__':raise SystemExit(main())
