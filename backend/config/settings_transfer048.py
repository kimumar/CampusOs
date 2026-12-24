"""Offline staging export from an explicitly selected, read-only SQLite SNAPSHOT."""
import os
from pathlib import Path
from .settings import *
path=Path(os.environ['CW_TRANSFER_SNAPSHOT']).resolve(strict=True)
if not path.is_file():raise RuntimeError('SQLite snapshot required')
DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':path.as_uri()+'?mode=ro','OPTIONS':{'uri':True,'timeout':10},'CONN_MAX_AGE':0}}
