"""Reversible legacy source reconciliation primitive, under a caller-held maintenance fence.
No independently enabled live CLI. Exact reviewed bytes only; preserve all originals.
"""
import json
import os
from pathlib import Path
from m01_install_transaction import atomic_bytes, safe_path, verify_exact
from verify_target05612 import verify, _stable_digest, validate_manifest, _unsafe


class LegacyReconciliation:
    def __init__(self, target, vault, base, candidate, policy, approved, guard):
        self.target = Path(target).absolute()
        self.vault = Path(vault).absolute()
        for root in (self.target, self.vault.parent):
            if any(_unsafe(p.lstat()) or not p.is_dir() for p in (root, *root.parents)):
                raise ValueError('Unsafe root or ancestor')
        if self.target in (self.vault, *self.vault.parents) or self.vault in self.target.parents:
            raise ValueError('Vault must be outside target')
        self.base, self.candidate = validate_manifest(base), validate_manifest(candidate)
        self.approved = {} if approved=={} else validate_manifest(approved)
        self.policy, self.guard = policy, guard
        if set(self.approved) & set(self.base):
            raise ValueError('Cannot reconcile authoritative baseline files')
        self.journal = self.vault/'legacy-transaction.json'

    def fenced(self):
        if self.guard() is not True:
            raise RuntimeError('Maintenance fence lost')

    def save(self, phase):
        atomic_bytes(self.journal, json.dumps({'schema':1, 'target':str(self.target),
            'approved':self.approved, 'guard':getattr(self.guard,'fingerprints',None),
            'phase':phase},sort_keys=True,indent=2).encode())

    def load(self):
        if _unsafe(self.vault.lstat()) or not self.vault.is_dir():
            raise RuntimeError('Unsafe vault')
        data=json.loads(safe_path(self.vault,'legacy-transaction.json').read_text())
        if (data.get('schema') != 1 or data.get('target') != str(self.target)
                or data.get('approved') != self.approved
                or data.get('guard') != getattr(self.guard,'fingerprints',None)):
            raise RuntimeError('Reconciliation identity mismatch')
        return data['phase']

    def inventory(self):
        report=verify(self.target,self.base,strict_inventory=True,validation_policy=self.policy)
        if not report['expected_paths_match']:
            raise RuntimeError('Baseline or inventory not verified')
        return {r['path']:_stable_digest(self.target,r['path']) for r in report['legacy_files_requiring_live_reconciliation']}

    def prepare(self):
        self.fenced()
        if self.inventory() != self.approved:
            raise RuntimeError('Current legacy inventory differs from explicit reviewed hashes')
        if self.target.stat().st_dev != self.vault.parent.stat().st_dev:
            raise RuntimeError('Same-volume private vault required')
        self.vault.mkdir(mode=0o700,exist_ok=False)
        self.save('prepared')

    def state_of(self, name):
        original=safe_path(self.target,name); archived=safe_path(self.vault,'originals/'+name)
        present=[]
        for root,path,relative in ((self.target,original,name),(self.vault,archived,'originals/'+name)):
            if path.exists() or path.is_symlink():
                if _stable_digest(root,relative)!=self.approved[name]:
                    raise RuntimeError('Legacy bytes changed: '+name)
                present.append(path)
        if not present:
            raise RuntimeError('Both copies missing: '+name)
        if len(present)==2 and not os.path.samefile(*present):
            raise RuntimeError('Ambiguous duplicate legacy files: '+name)
        return original,archived,original in present,archived in present

    def move(self, name, *, restore):
        self.fenced()
        original,archived,has_original,has_archived=self.state_of(name)
        src,dst=(archived,original) if restore else (original,archived)
        has_src,has_dst=(has_archived,has_original) if restore else (has_original,has_archived)
        if not has_src:
            return
        if not has_dst:
            dst.parent.mkdir(parents=True,exist_ok=True)
            safe_path(self.target if restore else self.vault,name if restore else 'originals/'+name)
            # Hard-link creation is exclusive (never replaces a destination), then
            # remove the old name only after verifying both paths refer to the same bytes.
            os.link(src,dst,follow_symlinks=False)
        self.fenced()
        self.state_of(name)
        if not os.path.samefile(src,dst):
            raise RuntimeError('Legacy link identity mismatch')
        src.unlink()
        self.state_of(name)

    def apply(self):
        self.fenced(); phase=self.load()
        if phase not in ('prepared','moving','reconciled'):
            raise RuntimeError('Invalid reconciliation apply phase')
        current=self.inventory()
        if (phase=='prepared' and current!=self.approved) or any(self.approved.get(n)!=h for n,h in current.items()):
            raise RuntimeError('Legacy inventory changed before apply')
        for name in self.approved:self.state_of(name)
        self.save('moving')
        for name in sorted(self.approved):
            self.move(name,restore=False)
        self.fenced()
        verify_exact(self.target,self.base,strict_inventory=True)
        self.save('reconciled')

    def verify_archive(self):
        self.fenced()
        if self.load()!='reconciled':raise RuntimeError('Reconciliation not complete')
        for name,expected in self.approved.items():
            if _stable_digest(self.vault,'originals/'+name)!=expected:
                raise RuntimeError('Archived legacy bytes changed: '+name)
        return True

    def rollback(self):
        """Only after source/database rollback, before restart intent. Never overwrite candidate bytes."""
        self.fenced(); phase=self.load()
        if phase not in ('prepared','moving','reconciled','restoring','restored'):
            raise RuntimeError('Invalid rollback phase')
        current=self.inventory()
        if any(self.approved.get(n)!=h for n,h in current.items()):
            raise RuntimeError('Unexpected inventory before rollback')
        # Check every collision before touching any file.
        for name in self.approved:self.state_of(name)
        self.save('restoring')
        for name in sorted(self.approved):self.move(name,restore=True)
        self.fenced()
        if self.inventory()!=self.approved:raise RuntimeError('Restored inventory differs')
        self.save('restored')
