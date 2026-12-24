"""Check actual AAB native ELF LOAD alignment and bundletool config (no external calls)."""
import argparse, re, struct, zipfile
from pathlib import Path


def elf64_aligned(data,*,abi=None):
    if len(data)<64 or data[:4]!=b'\x7fELF' or data[4]!=2 or data[5]!=1 or data[6]!=1:raise ValueError('Expected little-endian 64-bit ELF')
    machine=struct.unpack_from('<H',data,18)[0]
    if abi is not None and machine!={'arm64-v8a':183,'x86_64':62}[abi]:raise ValueError('ELF machine does not match bundle ABI')
    offset=struct.unpack_from('<Q',data,32)[0];size,count=struct.unpack_from('<HH',data,54)
    if size!=56 or not 1<=count<=1024 or offset<64 or offset+size*count>len(data):raise ValueError('Invalid program header table')
    loads=0
    for i in range(count):
        typ,flags,off,vaddr,paddr,filesz,memsz,align=struct.unpack_from('<IIQQQQQQ',data,offset+i*size)
        if typ!=1:continue
        loads+=1
        if align<16384 or align&(align-1) or (off-vaddr)%align or off+filesz>len(data) or filesz>memsz:raise ValueError('Native LOAD segment not 16 KB compatible')
    if not loads:raise ValueError('No ELF LOAD segments')
    return True


def check_bundle(aab,config):
    if not re.search(r'\bPAGE_ALIGNMENT_16K\b',config) or re.search(r'\bPAGE_ALIGNMENT_4K\b',config):raise ValueError('Bundle configuration lacks explicit 16 KB alignment')
    with zipfile.ZipFile(aab) as z:
        names=z.namelist()
        if len(names)!=len(set(names)):raise ValueError('Duplicate bundle entry')
        libraries=[n for n in names if re.fullmatch(r'[^/]+/lib/(arm64-v8a|x86_64)/[^/]+\.so',n)]
        if not any('/arm64-v8a/' in n for n in libraries):raise ValueError('Expected arm64 native libraries in Flutter bundle')
        for n in libraries:
            if z.getinfo(n).file_size>256*1024*1024:raise ValueError('Native library exceeds inspection bound')
            try:elf64_aligned(z.read(n),abi=n.split("/")[2])
            except ValueError as exc:raise ValueError(f'{n}: {exc}') from exc
    return len(libraries)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('bundle',type=Path);p.add_argument('config',type=Path);a=p.parse_args()
    print(f'Checked {check_bundle(a.bundle,a.config.read_text(encoding="utf-8-sig"))} 64-bit native libraries. Device acceptance remains required.')
if __name__=='__main__':main()
