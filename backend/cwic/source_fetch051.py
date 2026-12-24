"""Owner-approved HTTPS JSON feed retrieval. No redirects, private addresses,
credentials, cookies, proxy or arbitrary network destinations. DNS is pinned per call.
"""
import http.client, ipaddress, json, socket, ssl, time
from urllib.parse import urlsplit

MAX_BYTES=2*1024*1024

def validate_url(url, allowed_hosts):
    if not isinstance(url,str) or len(url)>2048 or any(ord(c)<33 or ord(c)==127 for c in url) or '\\' in url:raise ValueError('Invalid URL')
    u=urlsplit(url)
    if u.scheme!='https' or u.hostname not in allowed_hosts or u.username or u.password or u.port not in (None,443) or u.fragment:raise ValueError('Unapproved HTTPS URL')
    return u

def resolve_public(host):
    ips=sorted({a[4][0] for a in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)})
    if not ips or any(not ipaddress.ip_address(a).is_global for a in ips):raise ValueError('Non-public destination')
    return ips

from cwic.optional_transport_r123 import BoundedResponse

class PinnedConnection(http.client.HTTPSConnection):
    response_class=BoundedResponse
    def __init__(self,host,ip):
        super().__init__(host,443,timeout=8,context=ssl.create_default_context());self.ip=ip
    def connect(self):
        raw=socket.create_connection((self.ip,443),self.timeout)
        try:self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
        except BaseException:raw.close();raise

def fetch_json(url,allowed_hosts):
    from .shared_source055n import retrieve
    return json.loads(retrieve(url,allowed_hosts,'json'))

def worklife_rows(data):
    from .policy import safe_worklife_url
    if not isinstance(data,dict) or type(data.get('catalogue_version')) is not int or not isinstance(data.get('tools'),list) or not 1<=len(data['tools'])<=5000:raise ValueError('Invalid catalogue')
    import re
    seen=set(); rows=[]
    for r in data['tools']:
        if not isinstance(r,dict):raise ValueError('Invalid tool')
        key,name,url,category,active=(r.get(k) for k in ('tool_id','name','url','category','active'))
        if not isinstance(key,str) or not re.fullmatch('[a-zA-Z0-9_-]{1,80}',key) or key in seen or not isinstance(name,str) or not 1<=len(name.strip())<=120 or not isinstance(category,str) or not 1<=len(category.strip())<=80 or type(active) is not bool or not safe_worklife_url(url):raise ValueError('Invalid tool')
        seen.add(key);rows.append({'tool_id':key,'name':name.strip(),'url':url,'category':category.strip(),'active':active})
    return rows

def opportunity_rows(data,allowed_hosts):
    """An approved publisher feed supplies candidates, not eligibility proof."""
    if not isinstance(data,dict) or not isinstance(data.get('opportunities'),list) or len(data['opportunities'])>1000:raise ValueError('Invalid opportunities feed')
    from datetime import datetime
    categories={'scholarship','grant','fellowship','competition','hackathon','certification','exchange','conference','research','entrepreneurship','innovation','academic_development'}
    seen=set();rows=[]
    for row in data['opportunities']:
        if not isinstance(row,dict):raise ValueError('Invalid opportunity')
        title,url,evidence,category,deadline=(row.get(k) for k in ('title','source_url','evidence','category','deadline'))
        validate_url(url,allowed_hosts)
        if len(url)>1000 or url in seen or not isinstance(title,str) or not 1<=len(title.strip())<=200 or not isinstance(evidence,str) or not 1<=len(evidence.strip())<=4000 or not isinstance(category,str) or category not in categories:raise ValueError('Invalid opportunity fields')
        if deadline is not None:
            if not isinstance(deadline,str):raise ValueError('Invalid deadline')
            deadline=datetime.fromisoformat(deadline.replace('Z','+00:00'))
            if deadline.tzinfo is None or deadline.utcoffset() is None:raise ValueError('Deadline requires timezone')
        seen.add(url);rows.append({'title':title.strip(),'source_url':url,'evidence':evidence.strip(),'category':category,'deadline':deadline})
    return rows


def candidate_opportunity_rows(data,allowed_hosts):
    """Automatic discovery only: isolate malformed rows and leave publication to official-page verification."""
    if not isinstance(data,dict) or not isinstance(data.get('opportunities'),list) or len(data['opportunities'])>1000:raise ValueError('Invalid opportunities feed')
    rows=[];seen=set();rejected=0
    from .discovery053 import category as classify
    for original in data['opportunities']:
        if not isinstance(original,dict):rejected+=1;continue
        row=dict(original)
        title=row.get('title'); evidence=row.get('evidence')
        if isinstance(title,str) and isinstance(evidence,(str,type(None))):
            if not row.get('category'):row['category']=classify(title+' '+(evidence or ''))
            if not evidence:row['evidence']='Unverified feed candidate; official-page verification required.'
        # Feed deadlines are hints only. Official-page deadline must be independently confirmed.
        row['deadline']=None
        try:valid=opportunity_rows({'opportunities':[row]},allowed_hosts)[0]
        except (ValueError,TypeError,KeyError,AttributeError):rejected+=1;continue
        if valid['source_url'] in seen:continue
        seen.add(valid['source_url']);rows.append(valid)
    return rows,rejected
