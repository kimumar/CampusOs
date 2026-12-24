"""Conservative read-only official ATS discovery. Never auto-publishes jobs.

Input: explicitly configured, approved employer boards. Output: review candidates.
No credentials, arbitrary URLs, scraping, or local database access required.
"""
import json
import re
import time
from datetime import datetime, timezone
from html import unescape
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

MAX_RESPONSE = 6_000_000
MAX_ITEMS_PER_BOARD = 500
MAX_BOARDS = 80
LEVER_PAGE_SIZE = 75
MAX_DETAIL_LOOKUPS_PER_BOARD = 30


def plain(text, limit=5000):
    text = re.sub(r"<[^>]*>", " ", str(text or ""))
    return re.sub(r"\s+", " ", unescape(text)).strip()[:limit]


def fetch_json(url, opener=urlopen):
    if not url.startswith(("https://boards-api.greenhouse.io/v1/boards/", "https://api.lever.co/v0/postings/")):
        raise ValueError("Only official HTTPS Greenhouse or Lever endpoints allowed")
    if opener is urlopen:
        from campus_gigs.safety036 import Transport
        return json.loads(Transport({'boards-api.greenhouse.io','api.lever.co'},budget=3,max_bytes=MAX_RESPONSE).get(url))
    req = Request(url, headers={"User-Agent": "CampusWalkJobDiscovery/0.1 (respectful weekly read-only feed)", "Accept": "application/json"})
    with opener(req, timeout=15) as response:
        data = response.read(MAX_RESPONSE + 1)
        if len(data) > MAX_RESPONSE: raise ValueError("Response exceeds safety size limit")
        return json.loads(data.decode("utf-8"))


def board_endpoint(source):
    provider = source.get("provider", "").lower()
    token = source.get("board", "")
    if not isinstance(token, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{2,80}", token):
        raise ValueError("Invalid employer board token")
    if provider == "greenhouse": return "https://boards-api.greenhouse.io/v1/boards/" + quote(token) + "/jobs?content=true"
    if provider == "lever": return "https://api.lever.co/v0/postings/" + quote(token) + "?mode=json"
    raise ValueError("Unsupported provider")


def normalise(source, payload):
    provider = source["provider"].lower()
    raw = payload.get("jobs", []) if provider == "greenhouse" else payload
    if not isinstance(raw, list): raise ValueError("Unexpected API payload")
    candidates = []
    for job in raw[:MAX_ITEMS_PER_BOARD]:
        if not isinstance(job, dict): continue
        external_id = str(job.get("id", ""))[:160]
        if not external_id: continue
        title = plain(job.get("title") or job.get("text"))[:240]
        link = job.get("absolute_url") if provider == "greenhouse" else job.get("hostedUrl")
        if not isinstance(link,str) or not link.startswith("https://") or not title: continue
        location = job.get("location", {})
        if isinstance(location,dict): location = location.get("name", "")
        description = (job.get("content") or "") if provider == "greenhouse" else (job.get("descriptionPlain") or job.get("description") or "")
        # Some Greenhouse employers expose a structured Workplace Type field.
        # Use it where present; never guess "remote" from perks.
        workplace = str(job.get('workplaceType', '') or '')
        if provider == 'greenhouse' and not workplace:
            metadata = job.get('metadata') or []
            if isinstance(metadata, list):
                for field in metadata:
                    if not isinstance(field, dict): continue
                    if str(field.get('name','')).strip().lower() in {'workplace type','work arrangement','work mode','workplace location'}:
                        workplace = str(field.get('value','') or '')
                        break
        candidates.append({
            "source": source["name"], "provider":provider, "source_id":external_id,
            "title":title, "employer":source["employer"], "location":plain(location)[:160],
            "description":"", "_screening_description":plain(description, limit=10000), "workplace_type":workplace.strip().lower(), "application_url":link,
            "paid_confirmed":False, "nigeria_eligible":False, "undergraduate_eligible":False,
            "review_required":True,
        })
    return candidates


def collect(config, fetcher=fetch_json):
    """Bounded official ATS discovery. Never retain descriptions in database.

    Lever postings paginate; large Greenhouse feeds fall back to a lightweight
    listing plus limited individual detail lookups. No arbitrary URL fetching.
    """
    sources = config.get("sources", [])
    if not isinstance(sources, list) or len(sources) > MAX_BOARDS:
        raise ValueError("Invalid number of sources")
    output = {"generated_at": datetime.now(timezone.utc).isoformat(),
              "candidates": [], "errors": [], "boards_checked": 0}
    used = set()
    for source in sources:
        try:
            if not source.get("approved_for_discovery", False):
                continue
            if not all(source.get(k) for k in ("name", "employer", "board", "provider")):
                raise ValueError("Missing source metadata")
            endpoint = board_endpoint(source)
            output["boards_checked"] += 1
            if source['provider'].lower() == 'lever':
                # Official public Postings API documents skip/limit pagination.
                # Each page is independently capped by fetch_json's safety limit.
                skip = 0
                limit = LEVER_PAGE_SIZE
                while skip < MAX_ITEMS_PER_BOARD:
                    current = min(limit, MAX_ITEMS_PER_BOARD - skip)
                    try:
                        page = fetcher(endpoint + '&skip=' + str(skip) + '&limit=' + str(current))
                    except ValueError as exc:
                        # Reduce a too-large page rather than abandon the board.
                        if 'safety size limit' in str(exc) and current > 10:
                            limit = max(10, current // 2)
                            continue
                        raise
                    if not isinstance(page, list):
                        raise ValueError('Unexpected Lever payload')
                    _add_candidates(source, page, used, output)
                    skip += len(page)
                    if len(page) < current:
                        break
                    time.sleep(0.15)
            else:
                try:
                    payload = fetcher(endpoint)
                except ValueError as exc:
                    if 'safety size limit' not in str(exc):
                        raise
                    # Greenhouse can return descriptions for each job, vastly
                    # inflating the board response. Fetch metadata and inspect
                    # a limited set of likely junior postings individually.
                    lightweight = endpoint.replace('content=true', 'content=false')
                    payload = fetcher(lightweight)
                    jobs = payload.get('jobs', []) if isinstance(payload, dict) else []
                    if not isinstance(jobs, list):
                        raise ValueError('Unexpected Greenhouse listing')
                    for job in jobs[:MAX_ITEMS_PER_BOARD]:
                        if not isinstance(job, dict) or not _promising_title(job.get('title', '')):
                            continue
                        if not job.get('id') or MAX_DETAIL_LOOKUPS_PER_BOARD <= 0:
                            continue
                        # Limit outbound requests on large boards. A missing
                        # detail is held by the screening rules, not invented.
                        if '_detail_count' not in payload:
                            payload['_detail_count'] = 0
                        if payload['_detail_count'] >= MAX_DETAIL_LOOKUPS_PER_BOARD:
                            break
                        payload['_detail_count'] += 1
                        detail_url = lightweight.split('?')[0] + '/' + quote(str(job['id']))
                        try:
                            detail = fetcher(detail_url)
                            if isinstance(detail, dict) and detail.get('content'):
                                job['content'] = detail['content']
                        except (ValueError, HTTPError, URLError, TimeoutError, json.JSONDecodeError):
                            pass
                        time.sleep(0.1)
                _add_candidates(source, payload, used, output)
        except (ValueError, KeyError, HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            output['errors'].append({'source': str(source.get('name', 'unknown')),
                                     'reason': str(exc)[:300]})
        time.sleep(0.15)
    return output


def _promising_title(title):
    return bool(re.search(r'\b(intern|junior|entry.level|graduate|trainee|apprentice|assistant|associate|support|coordinator|tutor|writer|editor|annotator|transcrib|customer service|data entry|enumerator|research|field officer|community|operations)\b', str(title), re.I))


def _add_candidates(source, payload, used, output):
    for item in normalise(source, payload):
        item['reuse_approved'] = bool(source.get('approved_for_reuse', False))
        item['source_link_only'] = not item['reuse_approved']
        key = (item['source'], item['source_id'])
        if key not in used:
            output['candidates'].append(item)
            used.add(key)
