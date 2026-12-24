"""Remove only the explicitly selected GUID validation stage, never a cutover/backup."""
import argparse
import re
import shutil
import stat
from pathlib import Path


def safe_dir(path):
    st = path.lstat()
    return stat.S_ISDIR(st.st_mode) and not getattr(st, 'st_file_attributes', 0) & 0x400


def cleanup(workspace, stage):
    workspace, stage = Path(workspace).absolute(), Path(stage).absolute()
    if (workspace.name != 'CampusWalk-M08-Validation' or stage.parent != workspace
            or not re.fullmatch(r'[0-9a-f]{32}', stage.name)
            or any(not safe_dir(p) for p in (stage, workspace, *workspace.parents))):
        raise ValueError('Not a plain owned validation workspace')
    # Require the staging identity files; refuse arbitrary directories. No traversal
    # through symlinks or Windows directory junctions by modern shutil.rmtree.
    for name in ('PACKAGE_CONTENT_SHA256.json', 'CANDIDATE_SOURCE_SHA256.json', 'BASELINE_SOURCE_SHA256.json'):
        p = stage / name
        st = p.lstat()
        if not stat.S_ISREG(st.st_mode) or getattr(st, 'st_file_attributes', 0) & 0x400:
            raise ValueError('Missing validation stage identity')
    shutil.rmtree(stage)
    if stage.exists():
        raise RuntimeError('Workspace removal incomplete')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', required=True)
    parser.add_argument('--stage', required=True)
    args = parser.parse_args()
    cleanup(args.workspace, args.stage)
