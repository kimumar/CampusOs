"""Set and verify Windows Defender Firewall rules for a provisioned runtime.
Owner-authorized installer requires elevation. Never changes firewall profiles,
removes other rules, or changes other programs. Real egress testing stays native.
"""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import subprocess
from managed_ollama_r131 import unlinked

# Permit no external IP destination through these executables. Loopback is
# separately verified by the daemon listener check; all other addresses blocked.
REMOTE=('0.0.0.0-126.255.255.255','128.0.0.0-255.255.255.255','::','::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff')
COMMAND=r'''
$ErrorActionPreference='Stop';$ProgressPreference='SilentlyContinue'
$program=$env:CW_AI_RULE_PROGRAM;$name=$env:CW_AI_RULE_NAME
$remote=@('0.0.0.0-126.255.255.255','128.0.0.0-255.255.255.255','::','::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff')
$profiles=@(Get-NetFirewallProfile -PolicyStore ActiveStore)
if($profiles.Count -ne 3 -or @($profiles | Where-Object {$_.Enabled -ne 'True'}).Count -ne 0){throw 'Firewall profiles disabled or unavailable'}
$rows=@()
foreach($direction in @('Outbound','Inbound')){
  $id=$name+'-'+$direction
  $rule=Get-NetFirewallRule -PolicyStore PersistentStore -Name $id -ErrorAction SilentlyContinue
  if(!$rule){New-NetFirewallRule -PolicyStore PersistentStore -Name $id -DisplayName $id -Direction $direction -Action Block -Enabled True -Profile Any -Program $program -RemoteAddress $remote | Out-Null}
  $active=@(Get-NetFirewallRule -PolicyStore ActiveStore -Name $id)
  if($active.Count -ne 1 -or $active[0].Action -ne 'Block' -or $active[0].Enabled -ne 'True' -or $active[0].Direction -ne $direction -or $active[0].Profile -ne 'Any'){throw 'Runtime isolation rule not active'}
  $app=@($active | Get-NetFirewallApplicationFilter);$addr=@($active | Get-NetFirewallAddressFilter)
  $port=@($active | Get-NetFirewallPortFilter);$service=@($active | Get-NetFirewallServiceFilter);$iface=@($active | Get-NetFirewallInterfaceFilter);$itype=@($active | Get-NetFirewallInterfaceTypeFilter)
  if($app.Count -ne 1 -or $app[0].Program -ine $program -or $addr.Count -ne 1 -or ($addr[0].LocalAddress -join ',') -ne 'Any' -or $port.Count -ne 1 -or $port[0].Protocol -ne 'Any' -or ($port[0].LocalPort -join ',') -ne 'Any' -or ($port[0].RemotePort -join ',') -ne 'Any' -or $service.Count -ne 1 -or $service[0].Service -ne 'Any' -or $iface.Count -ne 1 -or ($iface[0].InterfaceAlias -join ',') -ne 'Any' -or $itype.Count -ne 1 -or ($itype[0].InterfaceType -join ',') -ne 'Any'){throw 'Runtime isolation identity mismatch'}
  $rows+= [pscustomobject]@{direction=$direction;remote=@($addr[0].RemoteAddress)}
}
ConvertTo-Json -InputObject $rows -Compress -Depth 4
'''


def canonical_ranges(addresses):
    if not isinstance(addresses,(tuple,list)) or not 1<=len(addresses)<=256:raise ValueError('Invalid firewall address list')
    ranges={4:[],6:[]}
    for value in addresses:
        if not isinstance(value,str) or len(value)>160:raise ValueError('Invalid firewall range')
        if '-' in value:
            a,b=(ipaddress.ip_address(x.strip()) for x in value.split('-',1))
            if a.version!=b.version or int(a)>int(b):raise ValueError('Invalid firewall range')
        else:
            network=ipaddress.ip_network(value.strip(),strict=False);a,b=network.network_address,network.broadcast_address
        ranges[a.version].append((int(a),int(b)))
    merged={}
    for version,parts in ranges.items():
        merged[version]=[]
        for a,b in sorted(parts):
            if merged[version] and a<=merged[version][-1][1]+1:
                old=merged[version].pop();merged[version].append((old[0],max(old[1],b)))
            else:merged[version].append((a,b))
    return merged


def verify_rule_rows(rows):
    if not isinstance(rows,list) or len(rows)!=2 or {r.get('direction') for r in rows if isinstance(r,dict)}!={'Inbound','Outbound'}:raise ValueError('Missing active isolation rules')
    expected=canonical_ranges(REMOTE)
    if any(canonical_ranges(row.get('remote'))!=expected for row in rows):raise ValueError('Runtime isolation remote ranges changed')


def enforce_windows_isolation(executable):
    if os.name!='nt':raise ValueError('Windows firewall isolation requires Windows')
    exe=unlinked(executable);root=exe.parent
    system=unlinked(Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe')
    if not system.is_absolute() or not system.is_file():raise ValueError('Windows system PowerShell unavailable')
    programs=sorted(p for p in root.rglob('*') if p.is_file() and p.suffix.lower()=='.exe')
    if not 1<=len(programs)<=64 or exe not in programs:raise ValueError('Invalid runtime executable inventory')
    for p in programs:
        unlinked(p)
        key=hashlib.sha256(os.path.normcase(str(p)).encode()).hexdigest()[:32]
        env={**os.environ,'CW_AI_RULE_PROGRAM':str(p),'CW_AI_RULE_NAME':'CampusWalk-PrivateAI-'+key}
        result=subprocess.run([str(system),'-NoProfile','-NonInteractive','-Command',COMMAND],env=env,check=True,timeout=30,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL).stdout
        if not result or len(result)>65536:raise ValueError('Invalid firewall evidence')
        verify_rule_rows(json.loads(result))
