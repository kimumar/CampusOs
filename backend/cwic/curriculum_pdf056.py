"""Local, explicitly reviewed PDF text-table extraction; not general document OCR."""
import json, os, re, subprocess, tempfile
from pathlib import Path
from .curriculum_csv056 import FIELDS
from .registry_rules055n import reviewed_rows
from .bounded_process_r124 import capture


def canonical_text(text, code, name):
    rows=[]
    pages=text.split('\f')
    if pages[-1].strip()=='' : pages.pop()
    if not 1<=len(pages)<=10:raise ValueError('Only complete PDF documents of up to ten pages supported')
    for page in pages:
        lines=[line.strip() for line in page.splitlines() if line.strip()]
        if not lines:raise ValueError('Empty or scanned PDF page')
        def cells(line):return re.split(r' {2,}',line)
        header=tuple(re.sub(r'[^a-z0-9]+','_',x.casefold()).strip('_') for x in cells(lines[0]))
        if header!=FIELDS or len(lines)<2:raise ValueError('Explicit curriculum table required on every page')
        for line in lines[1:]:
            row=cells(line)
            if len(row)!=len(FIELDS) or len(rows)>=1000:raise ValueError('Ambiguous curriculum row')
            rows.append(dict(zip(FIELDS,row)))
    raw=json.dumps({'university':{'code':code,'name':name},'courses':rows},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    reviewed_rows(raw)
    return raw


def canonical_pdf(raw,code,name,executable):
    if not isinstance(raw,bytes) or not 0<len(raw)<=1048576 or not raw.startswith(b'%PDF-'):raise ValueError('Bounded PDF required')
    path=Path(executable)
    if not path.is_absolute() or not path.is_file():raise ValueError('Configure an absolute local pdftotext executable')
    with tempfile.TemporaryDirectory(prefix='cw_registry_') as tmp:
        src=Path(tmp)/'curriculum.pdf';src.write_bytes(raw)
        env={k:v for k,v in os.environ.items() if k.upper() in {'PATH','SYSTEMROOT','WINDIR','TEMP','TMP','LANG','LC_ALL'}}
        try:
            # Extract an extra page to detect and refuse truncation, never import a partial document.
            data=capture([str(path),'-f','1','-l','11','-layout','-enc','UTF-8',str(src),'-'],cwd=tmp,env=env,cap=1048576)
        except (OSError,subprocess.SubprocessError) as exc:raise ValueError('Local PDF extraction failed') from exc
    if len(data)>1048576 or not data.endswith(b'\f'):raise ValueError('Incomplete PDF text extraction')
    return canonical_text(data.decode('utf-8'),code,name)
