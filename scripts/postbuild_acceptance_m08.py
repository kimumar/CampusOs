"""Post-build checks for a disposable Flutter tree; never change canonical source.
A narrowly pinned owner-reported native run can be reused while still fresh.
No production authorization and no arbitrary receipt import.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from verify_target05612 import read_manifest, verify, _stable_digest, _unsafe

GENERATED = frozenset({
    'mobile/.flutter-plugins-dependencies',
    'mobile/android/app/src/main/java/io/flutter/plugins/GeneratedPluginRegistrant.java',
    'mobile/ios/Runner/GeneratedPluginRegistrant.m',
    'mobile/macos/Flutter/GeneratedPluginRegistrant.swift',
})
OLD_STAGE = '64c8eebe07894deab2cbea4dc6204178'
OLD_RUN = 'CampusWalk-M08-Cutover-5da397a91065495aa74348cfede225ea'
STAMP = '20261207_112459_b1b9ccdb85e64b5dbbafbf72ff5c720b'
OLD_PACKAGE = 'de27cf92d6edf35110a928e142f66b4565359473e0c2dc99adb55851194fa5f5'
OLD_CANDIDATE = 'd93caf97226dde49b2e6b018788b2e0794da3afde31a6846a83d87446b678c3c'
OLD_NATIVE = '414c0863a674b69e9e308aba8100ed1298e123093f99e7155cb6f3c458454ec4'
OLD_APK = 'b697ba552a8bc56c7316ea5a335430e8a4ddfdb852ad03237bd09591a7d32d6a'
OLD_GENERATED = {
    'mobile/.flutter-plugins-dependencies': '1ab0120255460dd08f49e1fe0c1efeb45bfff3c5ec7746c1ba1ec36aa8d98a9f',
    'mobile/android/app/src/main/java/io/flutter/plugins/GeneratedPluginRegistrant.java': '915d3b44c6c40aaeec5df0a9e4b8e9b9e4b80320baf348f9bbb556209a626fcc',
    'mobile/ios/Runner/GeneratedPluginRegistrant.m': 'e15985e4edb05898969efe1aac05088b372ee3d6332170332ed882894df52597',
    'mobile/macos/Flutter/GeneratedPluginRegistrant.swift': '3d44ac3959af50b1349b6a40fc62a7d9d8da6cf4d4362b9263e792289e0844f9',
}
ONLY_REPAIR = frozenset({'scripts/Invoke-CampusWalk-M08.ps1',
    'scripts/Install-CampusWalk-M08-Unified.ps1',
    'scripts/postbuild_acceptance_m08.py', 'scripts/test_postbuild_acceptance_m08.py'})
APK_PATH = 'mobile/build/app/outputs/flutter-apk/app-debug.apk'


def stable(root, name):
    root = Path(root).absolute()
    if any(_unsafe(p.lstat()) for p in (root,*root.parents)):
        raise ValueError('Unsafe acceptance root')
    return _stable_digest(root,name)


def compare_build_tree(stage, expected, *, exact_generated=None):
    # Verify ALL canonical candidate paths except four exact, known tool outputs.
    # Missing/linked/unreadable generated paths still fail. Never accept their
    # build-machine-specific bytes as live installed source or rewrite manifests.
    if not GENERATED <= set(expected):
        raise ValueError('Generated path inventory missing')
    rows = verify(stage,expected)
    changes = {}
    for finding in rows['findings']:
        if finding['path'] not in GENERATED or finding['reason'] != 'hash_mismatch':
            raise ValueError('Unexpected candidate drift: '+finding['path'])
        changes[finding['path']] = finding['actual']
    if exact_generated is not None:
        actual = {p: stable(stage,p) for p in GENERATED}
        if actual != exact_generated:
            raise ValueError('Prior build generated outputs differ from reported hashes')
    return changes


def fresh_check(package,stage):
    for name in ('BASELINE_SOURCE_SHA256.json','CANDIDATE_SOURCE_SHA256.json','PACKAGE_CONTENT_SHA256.json','PATCH_MANIFEST.json'):
        if stable(package,name)!=stable(stage,name):
            raise ValueError('Build manifest drift: '+name)
    return compare_build_tree(stage,read_manifest(Path(package)/'CANDIDATE_SOURCE_SHA256.json'))


def unchanged_product(old,new):
    if set(old)-set(new) or {p for p in set(old)|set(new) if old.get(p)!=new.get(p)}-ONLY_REPAIR:
        raise ValueError('Prior acceptance does not cover changed product source')


def reuse_check(package,run,localappdata,selected,plan_hash,*,now=None):
    package,run,localappdata=map(Path,(package,run,localappdata))
    old=localappdata/'CampusWalk-M08-Validation'/OLD_STAGE
    previous=localappdata/OLD_RUN
    for name,digest in [('PACKAGE_CONTENT_SHA256.json',OLD_PACKAGE),('CANDIDATE_SOURCE_SHA256.json',OLD_CANDIDATE)]:
        if stable(old,name)!=digest or stable(previous/'package',name)!=digest:
            raise ValueError('Prior package manifest drift')
    if stable(old,'BASELINE_SOURCE_SHA256.json')!=stable(package,'BASELINE_SOURCE_SHA256.json'):
        raise ValueError('Installed baseline changed')
    prior=read_manifest(old/'CANDIDATE_SOURCE_SHA256.json')
    current=read_manifest(package/'CANDIDATE_SOURCE_SHA256.json')
    unchanged_product(prior,current)
    if not verify(package,current)['expected_paths_match']:
        raise ValueError('Current pristine candidate drift')
    compare_build_tree(old,prior,exact_generated=OLD_GENERATED)
    # Verify the original, unchanged package was separately staged for cutover.
    if not verify(previous/'package',prior)['expected_paths_match']:
        raise ValueError('Prior pristine candidate drift')
    native='CampusWalk_05612A_Native_'+STAMP+'.txt'
    if stable(previous,native)!=OLD_NATIVE:
        raise ValueError('Prior native report not byte-identical to owner-supplied report')
    # Check the exact recorded successful native validation timestamp; never renew it.
    inner='CampusWalk_05612A_Validation_'+STAMP+'.txt'
    stable(previous,inner)
    raw=(previous/inner).read_bytes()
    transcript=raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
    if ('VALIDATE ONLY PASSED: no live source change or APK delivery.' not in transcript or
            'PASS: Debug APK built and verified against existing APK. Version code 2.' not in transcript or
            'End time: 20261207114250' not in transcript):
        raise ValueError('Prior successful native completion not established')
    epoch=dt.datetime(2026,12,7,11,42,50).timestamp()
    if not 0 <= (time.time() if now is None else now)-epoch <= 7200:
        raise ValueError('Prior native acceptance expired')
    # Only the exact prior pre-maintenance run, no partial live transaction.
    for name in ('validation.json','local-authorization.json','original-maintenance.json','precutover-original.sqlite3','backup/transaction.json','installation-completion.json'):
        if (previous/name).exists():raise ValueError('Prior run is not the reported pre-cutover failure')
    if stable(previous,'lan-plan.json')!=plan_hash or stable(run,'lan-plan.json')!=plan_hash:
        raise ValueError('LAN selection or managed profile changed since APK compilation')
    for name in ('lan-original.private.json','lan-candidate.private.json'):
        if stable(previous,name)!=stable(run,name):raise ValueError('Private LAN profile drift')
    plan=json.loads((run/'lan-plan.json').read_text(encoding='utf-8-sig'))
    if plan['new_ip']!=selected:raise ValueError('Current LAN differs from validated APK')
    if stable(old,APK_PATH)!=OLD_APK or (old/APK_PATH).stat().st_size<1048576:
        raise ValueError('Retained APK hash/size mismatch')
    return {'apk':str(old/APK_PATH),'apk_sha256':OLD_APK,'validated_epoch':int(epoch),'reused_owner_native_sha256':OLD_NATIVE}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['fresh','reuse']);p.add_argument('--package',required=True,type=Path);p.add_argument('--stage',type=Path);p.add_argument('--run',type=Path);p.add_argument('--selected');p.add_argument('--plan-hash');a=p.parse_args()
    try:
        if a.action=='fresh':result={'generated_changes':fresh_check(a.package,a.stage)}
        else:
            if os.name!='nt':raise ValueError('Owner-local Windows reuse only')
            result=reuse_check(a.package,a.run,os.environ['LOCALAPPDATA'],a.selected,a.plan_hash)
        print(json.dumps(result));return 0
    except (OSError,ValueError,KeyError,TypeError,UnicodeError) as exc:
        print('Post-build acceptance refused: '+str(exc),file=sys.stdout if a.action=='reuse' else sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
