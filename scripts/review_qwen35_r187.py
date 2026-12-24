"""Validate reviewed replacement evidence; never write activation flags or grant inference."""
import argparse,json,sys
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from cwic.replacement_acceptance_r187 import review
from cwic.replacement_benchmark_r187 import staging_identity
from cwic.local_model_identity_r127 import read_json
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('stage','runtime','manifest-sha256','runtime-sha256','benchmark','review'):p.add_argument('--'+k,required=True)
    a=p.parse_args();identity=staging_identity(a.stage,a.runtime,a.manifest_sha256,a.runtime_sha256);report,sha=read_json(a.benchmark,524288);owner,_=read_json(a.review,65536)
    print(json.dumps(review(report,identity,owner,report_sha=sha,now=datetime.now(timezone.utc)),indent=2))
