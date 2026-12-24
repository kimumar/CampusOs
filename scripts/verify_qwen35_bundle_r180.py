"""Verify a pre-acquired official bundle. No network, daemon launch or activation."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from cwic.model_identity_r180 import checked_bundle, validate_runtime_version
from cwic.local_model_identity_r127 import digest,file_digest

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('models-dir','expected-manifest-sha256','runtime-executable','expected-runtime-sha256','runtime-version','receipt'):p.add_argument('--'+k,required=True)
    p.add_argument('--independent-artifact-review',action='store_true');a=p.parse_args()
    try:
        import re
        if not a.independent_artifact_review:raise ValueError('Explicit artifact review required')
        validate_runtime_version(a.runtime_version)
        exe=Path(a.runtime_executable);out=Path(a.receipt)
        if not exe.is_absolute() or not exe.is_file() or any(x.is_symlink() for x in (exe,*exe.parents)) or file_digest(exe)!=digest(a.expected_runtime_sha256):raise ValueError('Runtime executable does not match independently reviewed digest')
        if not out.is_absolute() or out.exists() or any(x.is_symlink() for x in (out,*out.parents)):raise ValueError('New protected absolute receipt required')
        result=checked_bundle(a.models_dir,a.expected_manifest_sha256)
        result.update(runtime_sha256=digest(a.expected_runtime_sha256),runtime_version_declared=a.runtime_version,runtime_compatibility_verified=False,quality_verified=False,activation=False)
        with out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
        print('Bundle identity verified; runtime compatibility, benchmark and owner activation remain unverified.')
    except (ValueError,OSError,TypeError,KeyError) as e:p.exit(2,str(e)+'\n')
if __name__=='__main__':main()
