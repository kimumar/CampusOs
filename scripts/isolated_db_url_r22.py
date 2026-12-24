"""Construct the exact SQLite URL for an isolated Windows/Django fixture."""
import sys
from pathlib import Path
from urllib.parse import quote

def sqlite_url(path):
    return 'sqlite:///'+quote(Path(path).resolve().as_posix(),safe='/:')

if __name__=='__main__':
    print(sqlite_url(sys.argv[1]))
