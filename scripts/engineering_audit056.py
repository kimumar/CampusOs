"""Offline review of an explicit source-export tree. Never push or deploy.
Heuristic secret checks are not a substitute for a full history/secret review.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re

DIRECTORIES = ('backend', 'mobile', 'scripts', 'deploy048', 'deploy', '.github/workflows')
BLOCKED_PARTS = {'.git', '.venv', 'venv', '__pycache__', 'build', '.dart_tool', 'node_modules', 'media', 'backups', '.idea', '.gradle'}
BLOCKED_SUFFIXES = {'.db', '.sqlite', '.sqlite3', '.pem', '.key', '.p12', '.pfx', '.jks', '.keystore', '.clixml', '.dump', '.gpg', '.apk', '.aab', '.zip', '.log', '.pyc', '.hive', '.bak', '.env'}
BLOCKED_NAMES = {'local.properties', 'key.properties', 'google-services.json', 'googleservice-info.plist', 'service-account.json', 'credentials.json'}
PATTERNS = {
    'private key block': re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----'),
    'GitHub token': re.compile(rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b'),
    'Paystack live key': re.compile(rb'\bsk_live_[A-Za-z0-9]{30,}\b'),
    'AWS access key': re.compile(rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b'),
}


def unsafe_path(path):
    parts = [x.lower() for x in path.parts]
    name = parts[-1]
    return (bool(set(parts) & BLOCKED_PARTS) or name in BLOCKED_NAMES
            or path.suffix.lower() in BLOCKED_SUFFIXES or '.sqlite' in name
            or (name.startswith('.env') and name not in {'.env.example', '.env.production.example'}))


def audit(root):
    root = Path(root)
    findings = []
    inventory = {}
    for prefix in DIRECTORIES:
        base = root / prefix
        if not base.is_dir() or base.is_symlink() or any(p.is_symlink() for p in base.parents if p != root.parent):
            findings.append({'path': prefix, 'reason': 'missing directory or linked root'})
            continue
        for item in sorted(base.rglob('*')):
            rel = item.relative_to(root)
            if item.is_symlink() or unsafe_path(rel):
                findings.append({'path': rel.as_posix(), 'reason': 'private/generated path or symlink'})
                continue
            if not item.is_file():
                continue
            if item.stat().st_size > 5 * 1024 * 1024:
                findings.append({'path': rel.as_posix(), 'reason': 'oversized source file; review required'})
                continue
            data = item.read_bytes()
            inventory[rel.as_posix()] = hashlib.sha256(data).hexdigest()
            for label, pattern in PATTERNS.items():
                if pattern.search(data):
                    findings.append({'path': rel.as_posix(), 'reason': label})
            if item.suffix == '.py':
                try:
                    ast.parse(data, filename=rel.as_posix())
                except (SyntaxError, ValueError):
                    findings.append({'path': rel.as_posix(), 'reason': 'Python syntax error'})
    # No contents, tokens, private values or environment data in report.
    return {'files': len(inventory), 'findings': findings, 'sha256': inventory,
            'eligible_for_manual_review': not findings, 'production_authorized': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    report = audit(args.root.resolve())
    if args.report:
        # Do not overwrite prior evidence or another file.
        with args.report.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'sha256'}, indent=2))
    return 0 if not report['findings'] else 2

if __name__ == '__main__':
    raise SystemExit(main())
