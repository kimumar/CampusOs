"""Explicit backup scratch capacity guard. Never removes prior evidence."""
import argparse
import shutil
import sys
from pathlib import Path

FLOOR=256*1024*1024
CHUNK=1024*1024

def ensure_room(path,required=0):
    if type(required) is not int or required<0:raise ValueError('Invalid backup size')
    if shutil.disk_usage(Path(path)).free<FLOOR+required:raise ValueError('Insufficient scratch capacity; preserve existing backups')

def copy_stream(source,target):
    target=Path(target);ensure_room(target.parent)
    with target.open('xb') as output:
        for block in iter(lambda:source.read(CHUNK),b''):
            ensure_room(target.parent,len(block));output.write(block)
        output.flush()
    return target.stat().st_size

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('target',type=Path);a=p.parse_args()
    copy_stream(sys.stdin.buffer,a.target)
