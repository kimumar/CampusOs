"""Read optional provider secret from process env or per-user Windows DPAPI vault."""
from functools import lru_cache
import os, subprocess
from pathlib import Path

@lru_cache(maxsize=2)
def provider_key(name):
    if name not in ('HIMALAYAS_API_KEY','CAREERJET_API_KEY'):raise ValueError('Unknown provider')
    value=os.environ.get(name,'').strip()
    if value:return value
    if os.name!='nt' or not os.environ.get('LOCALAPPDATA'):return ''
    path=Path(os.environ['LOCALAPPDATA'])/'CampusWalkWorker038'/(name+'.clixml')
    if not path.is_file():return ''
    env={**os.environ,'CW044_SECRET_PATH':str(path)}
    command="$ErrorActionPreference='Stop'; $s=Import-Clixml -LiteralPath $env:CW044_SECRET_PATH; $p=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($s); try {[Console]::Write([Runtime.InteropServices.Marshal]::PtrToStringBSTR($p))} finally {[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($p)}"
    try:
        result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',command],env=env,capture_output=True,text=True,timeout=12,check=True)
        return result.stdout.strip()
    except (OSError,subprocess.SubprocessError):return ''
