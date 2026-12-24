"""Fixed per-installation private activation location for the managed Windows host.
No remote or request-controlled path. Explicit environment stop overrides it.
The host installer must establish owner/SYSTEM-only ACLs before publication.
"""
import hashlib
import os
from pathlib import Path
from .local_model_identity_r127 import read_json
from .grounded_draft_r130 import REVISION


def managed_root(target, *, local_appdata=None):
    target=Path(target).resolve(strict=True)
    base=Path(local_appdata if local_appdata is not None else os.environ.get('LOCALAPPDATA',''))
    if not base.is_absolute() or not base.is_dir():raise ValueError('Managed runtime location unavailable')
    key=hashlib.sha256(os.path.normcase(str(target)).encode()).hexdigest()[:24]
    return base/'CampusWalk-LiveRuntime'/'private-ai-r130'/key


def managed_directory(target, *, local_appdata=None):
    if os.name!='nt' and local_appdata is None:return None
    root=managed_root(target,local_appdata=local_appdata)
    if not root.is_dir() or any(p.is_symlink() for p in (root,*root.parents)) or os.path.lexists(root/'STOP'):return None
    if not (root/'deployment.json').is_file():return None
    record,_=read_json(root/'deployment.json',16384)
    if not isinstance(record,dict) or set(record)!={'schema','target','receipt_sha256','guard_revision'} or type(record['schema']) is not int or record['schema']!=1 or record['guard_revision']!=REVISION or os.path.normcase(record['target'])!=os.path.normcase(str(Path(target).resolve())):return None
    from .local_model_identity_r127 import digest
    digest(record['receipt_sha256'])
    return root
