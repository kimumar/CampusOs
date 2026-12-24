"""Read-only AAB DEX inventory. Local size is diagnostic, not Play coverage evidence."""
import argparse, hashlib, json, re
from pathlib import Path
from zipfile import ZipFile


def dex_inventory(bundle):
    with ZipFile(bundle) as archive:
        names=archive.namelist()
        if len(names)!=len(set(names)):
            raise ValueError('Duplicate bundle entries')
        files=[{'path':i.filename,'bytes':i.file_size} for i in archive.infolist()
               if re.fullmatch(r'[^/]+/dex/classes(?:[2-9]|[1-9][0-9]+)?\.dex',i.filename)]
        if not any(f['path']=='base/dex/classes.dex' for f in files):
            raise ValueError('Missing base DEX')
    total=sum(f['bytes'] for f in files)
    with open(bundle,'rb') as f:
        sha=hashlib.file_digest(f,'sha256').hexdigest()
    return {'bundle_sha256':sha,'dex_files':files,'uncompressed_dex_bytes':total,
            'local_above_10_decimal_mb':total>10_000_000,
            'play_coverage_percentages_verified':False,'play_memory_p90_verified':False,
            'play_product_requirements_accepted':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('bundle',type=Path);p.add_argument('output',type=Path)
    args=p.parse_args()
    report=dex_inventory(args.bundle)
    with args.output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    print(json.dumps(report))
