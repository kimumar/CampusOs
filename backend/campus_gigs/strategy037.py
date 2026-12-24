"""Pure, bounded recovery planning. Counts never include leads or fixtures."""
from datetime import timedelta
from urllib.parse import urlsplit
import re
from html.parser import HTMLParser

CRITICAL=1000
RECOVERY=1500

def plan(active, target, limit, approved, recent_raw, recent_published):
    target=max(RECOVERY,min(10000,int(target)))
    gap=max(0,target-active)
    yield_rate=recent_published/max(1,recent_raw) if recent_raw else None
    return {'critical':active<CRITICAL,'target':target,'gap':gap,
        'interval_hours':1 if active<CRITICAL else 3 if gap else 6,
        'batch':min(100,max(1,int(limit))*(2 if active<CRITICAL else 1)),
        'discovery_batch':40 if active<CRITICAL else 20 if gap else 8,
        'qualification_rate':yield_rate,'estimated_raw_needed':int(gap/yield_rate+0.999999) if yield_rate else None,
        'approved_sources':approved,'blocked_no_sources':approved==0}

def priority(last,now,contribution,underrepresented=False):
    # Age is dominant after 72 hours, yield breaks near ties. New sources first.
    if last is None:return 1e9
    age=max(0,(now-last).total_seconds()/3600)
    return age+min(12,contribution/5)+(6 if underrepresented else 0)

class Links(HTMLParser):
    def __init__(self):super().__init__();self.urls=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('a','iframe'):
            data=dict(attrs);url=data.get('href' if tag=='a' else 'src','')
            if url and len(self.urls)<3000:self.urls.append(url)

def extract_boards(html):
    parser=Links();parser.feed(html)
    domains={'boards.greenhouse.io':'greenhouse','job-boards.greenhouse.io':'greenhouse','jobs.lever.co':'lever','jobs.ashbyhq.com':'ashby','apply.workable.com':'workable','jobs.smartrecruiters.com':'smartrecruiters'}
    out={}
    for url in parser.urls:
        try:
            p=urlsplit(url)
            if p.scheme!='https' or p.username or p.password or p.port or p.hostname not in domains:continue
            token=p.path.strip('/').split('/')[0]
            if not re.fullmatch(r'[A-Za-z0-9_-]{2,80}',token) or token.lower() in ('jobs','careers','apply','search','embed'):continue
            root='https://'+p.hostname+'/'+token
            out[root]={'name':token+' ('+domains[p.hostname]+' lead)','provider':domains[p.hostname],'base_url':root}
        except ValueError:continue
    return list(out.values())


def discovery_interval_minutes(active,target):
    return 30 if active<CRITICAL else 120 if active<target else 1440
