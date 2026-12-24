"""Explicit offline synthetic benchmark of an independently reviewed staged bundle."""
import argparse,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from cwic.replacement_benchmark_r187 import run
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('stage','runtime','output','manifest-sha256','runtime-sha256'):p.add_argument('--'+k,required=True)
    p.add_argument('--network-isolation-reviewed',action='store_true');p.add_argument('--repetitions',type=int,default=1)
    a=p.parse_args();r=run(a.stage,a.runtime,a.output,expected_manifest=a.manifest_sha256,expected_runtime=a.runtime_sha256,isolated_network_reviewed=a.network_isolation_reviewed,repetitions=a.repetitions)
    print(json.dumps({'complete':r['complete'],'activation':False,'output':a.output}));sys.exit(0 if r['complete'] else 1)
