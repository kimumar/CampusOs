"""Read-only M18 check of exact reviewed legacy paths before native cutover."""
import argparse
import hashlib
import json
from pathlib import Path
from local_install_authority_m08 import inventory, read_legacy, regular, write_new


def inspect(package, target, approval):
    observed = inventory(package, target)
    approved = read_legacy(approval)
    if observed != approved:
        raise ValueError('Reviewed legacy inventory differs from current installed target')
    digest = hashlib.sha256(json.dumps(observed, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return {'schema': 1, 'target': str(Path(target).resolve()),
            'reviewed_legacy_paths': len(observed), 'legacy_inventory_sha256': digest,
            'approval_sha256': hashlib.sha256(Path(approval).read_bytes()).hexdigest(),
            'exact_inventory_match': True, 'live_files_changed': False,
            'legacy_archival_performed': False, 'installation_authorized': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package', required=True, type=Path)
    parser.add_argument('--target', required=True, type=Path)
    parser.add_argument('--approval', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    result = inspect(args.package, args.target, args.approval)
    write_new(args.output, result)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
