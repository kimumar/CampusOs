"""Exact replay of retained, narrowly enumerated source-history transitions.

Does not authorize source closure, provider acceptance, financial activation,
or replace the historical R182 baseline with a current-tree hash snapshot.
"""
import hashlib,json
from pathlib import Path

REGISTER='handoff/R330_RECORDED_LINEAGE_TRANSITIONS.json'
REGISTER_SHA256='c0ea99f0d4601ed99d66b905402557ccdccacad1289a46f895625bae3e676352'

def _digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def _load(path):
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result:raise ValueError('Duplicate lineage key: '+k)
            result[k]=v
        return result
    return json.loads(path.read_text(),object_pairs_hook=unique)

def verify_recorded_lineage(root):
    root=Path(root)
    if _digest(root/REGISTER)!=REGISTER_SHA256:raise ValueError('Recorded transition register changed')
    r=_load(root/REGISTER)
    if _digest(root/r['baseline'])!=r['baseline_sha256']:raise ValueError('Historical billing baseline changed')
    base=_load(root/r['baseline'])
    if base['parent']!='R182':raise ValueError('Wrong historical baseline')
    current={row['path']:row['sha256'] for row in base['billing_files']}
    current['backend/accounts/models.py']=r['model_baseline_sha256']
    last=182
    for step in r['transitions']:
        rev=step['revision'];path=root/step['manifest']
        if rev<=last or path.name!=f'CANDIDATE_SOURCE_SHA256_R{rev}.json' or _digest(path)!=step['manifest_sha256']:
            raise ValueError('Historical transition manifest mismatch')
        manifest=_load(path)
        actual={name:{'from':old,'to':manifest.get(name)} for name,old in current.items() if manifest.get(name)!=old}
        if actual!=step['changes'] or not actual or any(v['to'] is None for v in actual.values()):raise ValueError('Unrecorded billing/model transition')
        current.update({name:v['to'] for name,v in actual.items()});last=rev
    return current
