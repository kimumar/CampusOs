"""Read-only official public SmartRecruiters posting API adapter.

No jobs are auto-published. Approved company identifiers only. This API
provides discovery, not the right to republish descriptions in full.
"""
import json
import re
from html import unescape
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

MAX_BYTES = 4_000_000
MAX_PAGES = 8
MAX_PER_PAGE = 100


def endpoint(company, offset=0, limit=100):
    if not isinstance(company, str) or not re.fullmatch(r"[A-Za-z0-9_-]{2,100}", company):
        raise ValueError("Invalid SmartRecruiters company identifier")
    if not isinstance(offset, int) or offset < 0 or offset >= MAX_PAGES * MAX_PER_PAGE:
        raise ValueError("Invalid offset")
    if not isinstance(limit, int) or limit < 1 or limit > MAX_PER_PAGE:
        raise ValueError("Invalid limit")
    return ("https://api.smartrecruiters.com/v1/companies/" + company + "/postings?" +
            urlencode({"offset": offset, "limit": limit}))


def fetch(company, offset=0, opener=urlopen):
    if opener is urlopen:
        from campus_gigs.safety036 import Transport
        return json.loads(Transport({'api.smartrecruiters.com'},budget=3,max_bytes=MAX_BYTES).get(endpoint(company, offset)))
    request = Request(endpoint(company, offset), headers={
        "Accept": "application/json",
        "User-Agent": "CampusWalkJobDiscovery/0.2 (official public postings, review-only)"})
    with opener(request, timeout=15) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Oversized SmartRecruiters response")
    return json.loads(data.decode("utf-8"))


def clean(value, maximum):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(str(value or "")))).strip()[:maximum]


def normalize(source, response):
    if not isinstance(response, dict) or not isinstance(response.get("content"), list):
        raise ValueError("Malformed SmartRecruiters response")
    rows=[]
    for item in response["content"][:MAX_PER_PAGE]:
        if not isinstance(item, dict):
            continue
        job_id = clean(item.get("id"), 160)
        title = clean(item.get("name"), 240)
        if not job_id or not title or not re.fullmatch(r"[A-Za-z0-9_-]{5,160}", job_id):
            continue
        # SmartRecruiters supplies a canonical public posting URI. Never invent
        # an application URL by concatenating an arbitrary item from the feed.
        url = str(item.get("postingUrl") or item.get("jobAdUrl") or item.get("ref") or "")
        parsed=urlsplit(url)
        if parsed.scheme != "https" or parsed.hostname not in {
            "jobs.smartrecruiters.com", "www.smartrecruiters.com"}:
            continue
        loc=item.get("location") or {}
        if not isinstance(loc, dict): loc={}
        location=clean(", ".join(str(loc.get(k) or "") for k in ("city","region","country")), 160)
        remote=bool(item.get("remote"))
        rows.append({"source": source["name"], "provider":"smartrecruiters",
            "source_id":job_id,"title":title,"employer":source["employer"],
            "location":location,"description":"","_screening_description":"",
            "workplace_type":"remote" if remote else "unspecified",
            "application_url":url,"paid_confirmed":False,"nigeria_eligible":False,
            "undergraduate_eligible":False,"review_required":True,
            "reuse_approved":False,"source_link_only":True})
    return rows


def collect_approved(config, fetcher=fetch):
    sources=[s for s in config.get("sources", [])
             if isinstance(s, dict) and s.get("provider")=="smartrecruiters" and s.get("approved_for_discovery")]
    if len(sources)>80: raise ValueError("Too many employer boards")
    results={"candidates":[],"boards_checked":0,"errors":[]}
    seen=set()
    for s in sources:
        try:
            company=s["company"]; endpoint(company)
            results["boards_checked"]+=1
            for page in range(MAX_PAGES):
                batch=fetcher(company, page*MAX_PER_PAGE)
                for record in normalize(s,batch):
                    key=(record["provider"],record["source_id"])
                    if key not in seen:
                        seen.add(key);results["candidates"].append(record)
                if len(batch["content"])<MAX_PER_PAGE: break
        except (KeyError,ValueError,TypeError,TimeoutError,OSError,json.JSONDecodeError) as e:
            results["errors"].append({"source":str(s.get("name","unknown")),"reason":str(e)[:180]})
    return results
