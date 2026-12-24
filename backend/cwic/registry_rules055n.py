"""Reviewable canonical curriculum input. No automatic membership or grant creation."""
import re,json,hashlib

def reviewed_rows(raw):
    if not isinstance(raw,bytes) or len(raw)>1024*1024:raise ValueError('Invalid registry size')
    d=json.loads(raw)
    if not isinstance(d,dict) or set(d)!={'university','courses'}:raise ValueError('Invalid registry document')
    def text(v,n):
        if not isinstance(v,str) or not 1<=len(v)<=n or v!=v.strip() or any(ord(x)<32 or ord(x)==127 for x in v):raise ValueError('Invalid registry text')
        return v
    def code(v):
        if not re.fullmatch(r'[a-z0-9_-]{1,80}',text(v,80)):raise ValueError('Invalid canonical identifier')
        return v
    u=d['university']
    if not isinstance(u,dict) or set(u)!={'code','name'}:raise ValueError('Invalid university')
    uni=(code(u['code']),text(u['name'],200));courses=d['courses']
    if not isinstance(courses,list) or not 1<=len(courses)<=1000:raise ValueError('Invalid course count')
    result=[];seen=set();depts={}
    for row in courses:
        if not isinstance(row,dict) or set(row)!={'department_code','department_name','faculty','course_code','title','session'}:raise ValueError('Invalid course')
        dep=code(row['department_code']);name=text(row['department_name'],160);faculty=text(row['faculty'],120)
        if dep in depts and depts[dep]!=(name,faculty):raise ValueError('Conflicting department')
        depts[dep]=(name,faculty)
        c=text(row['course_code'],40);title=text(row['title'],160);session=text(row['session'],40);key=(dep,c.casefold(),session.casefold())
        if key in seen:raise ValueError('Duplicate course')
        seen.add(key);result.append((dep,name,faculty,c,title,session))
    return uni,result,hashlib.sha256(raw).hexdigest()
