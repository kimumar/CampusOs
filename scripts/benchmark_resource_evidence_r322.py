"""Offline read-only resource report. Never runs a model or contacts a service."""
import argparse,json,sys,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from cwic.resource_benchmark_rules_r322 import evaluate_resource_trials, plan_digest

def read(p):
    p=Path(p)
    if p.stat().st_size>16*1024*1024:raise ValueError('Input exceeds bound')
    return json.loads(p.read_bytes())

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,default=ROOT/'scripts/fixtures/resource_evaluation_r322.json')
    parser.add_argument('--candidate-manifest',type=Path,required=True)
    parser.add_argument('--observations',type=Path)
    parser.add_argument('--evidence-root',type=Path,required=True)
    args=parser.parse_args();plan=read(args.plan);candidate=hashlib.sha256(args.candidate_manifest.read_bytes()).hexdigest()
    batch=read(args.observations) if args.observations else {'schema':1,'plan_sha256':plan_digest(plan),'candidate_sha256':candidate,'observations':[]}
    print(json.dumps(evaluate_resource_trials(plan,batch,args.evidence_root,candidate),indent=2,sort_keys=True,allow_nan=False))
if __name__=='__main__':main()
