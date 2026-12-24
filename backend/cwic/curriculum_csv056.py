"""Explicit curriculum CSV contract; no heuristic course or credit inference."""
import csv,io,json
from .registry_rules055n import reviewed_rows
FIELDS=('department_code','department_name','faculty','course_code','title','session')

def canonical_curriculum(raw,university_code,university_name):
    if not isinstance(raw,bytes) or len(raw)>1024*1024:raise ValueError('Curriculum CSV size')
    reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''),strict=True)
    if tuple(reader.fieldnames or ())!=FIELDS:raise ValueError('Explicit curriculum columns required')
    rows=[]
    for row in reader:
        if len(rows)>=1000 or set(row)!=set(FIELDS) or any(not isinstance(v,str) for v in row.values()):raise ValueError('Invalid curriculum row')
        rows.append(row)
    canonical=json.dumps({'university':{'code':university_code,'name':university_name},'courses':rows},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    reviewed_rows(canonical)
    return canonical
