"""Stage pre-acquired verified Qwen3.5 artifacts in a NEW private directory only."""
import argparse,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from cwic.model_stage_r182 import stage

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','destination','expected-manifest-sha256','runtime-executable','expected-runtime-sha256','runtime-version'):p.add_argument('--'+k,required=True)
    p.add_argument('--independent-artifact-review',action='store_true');a=p.parse_args()
    try:
        receipt=stage(a.source,a.destination,expected_manifest=a.expected_manifest_sha256,executable=a.runtime_executable,expected_runtime=a.expected_runtime_sha256,runtime_version=a.runtime_version,reviewed=a.independent_artifact_review)
        print(json.dumps(receipt,indent=2));print('Staging only. No inference or activation authorized.')
    except (ValueError,OSError,TypeError,KeyError) as exc:p.exit(2,str(exc)+'\n')
if __name__=='__main__':main()
