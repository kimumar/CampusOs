"""Verify root-owned, commit- and snapshot-specific owner cutover attestation.
An attestation is not independent verification of writers on a remote source host.
"""
from datetime import datetime,timezone,timedelta
import json
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from cwic.release_gate056 import trusted_directory,trusted_read,timestamp


def validate(row,commit,digest,now):
    fields={'schema','commit','snapshot_sha256','source_fenced','source_backup_verified','owner_authorized','authorized_at','expires_at'}
    if not isinstance(row,dict) or set(row)!=fields or type(row['schema']) is not int or row['schema']!=1 or row['commit']!=commit or row['snapshot_sha256']!=digest:
        raise ValueError('Cold import approval identity mismatch')
    if not re.fullmatch('[a-f0-9]{40}',commit) or not re.fullmatch('[a-f0-9]{64}',digest) or any(row[k] is not True for k in ('source_fenced','source_backup_verified','owner_authorized')):
        raise ValueError('Cold import owner and source fence attestation required')
    issued,expires=timestamp(row['authorized_at']),timestamp(row['expires_at'])
    if not issued<=now<expires<=issued+timedelta(hours=24):raise ValueError('Cold import approval expired or invalid')
    return True


def main():
    directory=Path('/etc/campuswalk/release056')
    trusted_directory(directory)
    row=json.loads(trusted_read(directory/'sqlite-cutover.json',65536))
    validate(row,sys.argv[1],sys.argv[2],datetime.now(timezone.utc))
    print('Owner cold import attestation verified (source fencing independently required).')

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,TypeError,IndexError,KeyError):raise SystemExit('Cold import approval refused.')
