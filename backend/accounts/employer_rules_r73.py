"""Pure Group E intake rules; no payment or publication authority."""
from urllib.parse import urlsplit
from ipaddress import ip_address
from .campaign_rules_r64 import text


def vacancy(title,description,url,arrangement):
    url=text(url,1200)
    p=urlsplit(url)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.fragment or p.port is not None or '.' not in p.hostname or '\\' in url or any(ch.isspace() or ord(ch)<32 for ch in url):raise ValueError('Official public HTTPS application URL required')
    try:ip_address(p.hostname)
    except ValueError:pass
    else:raise ValueError('Public employer hostname required')
    if p.hostname.lower().endswith(('.local','.internal','.localhost','.test','.invalid')):raise ValueError('Public employer hostname required')
    if arrangement not in ('remote','onsite','hybrid'):raise ValueError('Invalid work arrangement')
    return {'title':text(title,240),'description':text(description,4000),'url':url,'arrangement':arrangement}


def transition(state,action):
    choices={('submitted','approve'):'verified',('submitted','reject'):'rejected',('verified','revoke'):'revoked',('published','revoke'):'revoked',('verified','reverify'):'verified',('published','reverify'):'verified',('submitted','reverify'):'verified'}
    if (state,action) not in choices:raise ValueError('Invalid independent vacancy review')
    return choices[state,action]
