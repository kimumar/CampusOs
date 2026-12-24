"""Pure policy for autonomous Campus Gigs source activation (Release 042)."""
from datetime import timedelta

POLICY_VERSION = "043a-public-and-attributed-partner-api"

# These providers expose documented public job listings or robots-permitted
# structured job pages intended for discovery/indexing. Campus Walk stores only factual vacancy fields and links applicants
# to the employer/ATS application page. It does not copy full job descriptions.
PUBLIC_API_POLICIES = {
    "himalayas": {"permission_url":"https://himalayas.app/terms", "api_host":"himalayas.app", "basis":"API terms permit commercial in-app display with visible credit and unchanged Himalayas Apply link; no onward syndication."},
    "jobicy": {"permission_url":"https://jobicy.com/jobs-rss-feed", "api_host":"jobicy.com", "basis":"Free public API permits commercial in-app display with visible Jobicy credit and original provider listing URL; no paid direct-link API."},
    "greenhouse": {
        "permission_url": "https://docs.greenhouse.io/job-board",
        "api_host": "boards-api.greenhouse.io",
        "basis": "Official public Job Board API; public job posts; factual fields and direct employer application link only.",
    },
    "lever": {
        "permission_url": "https://github.com/Lever/postings-api",
        "api_host": "api.lever.co",
        "basis": "Official public Postings API intended to power a job site; public postings and direct employer application link only.",
    },
    "ashby": {
        "permission_url": "https://developers.ashbyhq.com/docs/public-job-posting-api",
        "api_host": "api.ashbyhq.com",
        "basis": "Official public Job Postings API; listed and published postings only; factual fields and direct employer application link only.",
    },
    "smartrecruiters": {
        "permission_url": "https://developers.smartrecruiters.com/docs/posting-api",
        "api_host": "api.smartrecruiters.com",
        "basis": "Official Public Posting API; published postings only; factual fields and direct employer application link only.",
    },
    "workable": {
        "permission_url": "https://help.workable.com/hc/en-us/articles/115012771647-Using-the-Workable-API-to-create-a-careers-page",
        "api_host": "www.workable.com",
        "basis": "Official Workable public job-listing endpoints; published jobs only; factual fields and direct employer application link only.",
    },
    "recruitee": {
        "permission_url": "https://docs.recruitee.com/reference/intro-to-careers-site-api",
        "api_host": "employer.recruitee.com",
        "basis": "Documented public employer Careers Site API; limited factual link-only indexing, no description reuse; respect access and employer restrictions.",
    },
    "personio": {
        "permission_url": "https://developer.personio.de/v1.0/reference/get_xml",
        "api_host": "employer.jobs.personio.de or .com",
        "basis": "Documented employer-enabled XML vacancies feed; limited factual link-only indexing, no description reuse; respect access and employer restrictions.",
    },
    "structured": {
        "permission_url": "https://developers.google.com/search/docs/appearance/structured-data/job-posting",
        "api_host": "robots-checked-employer-host",
        "basis": "Public individual job page with JobPosting structured data; robots.txt must permit CampusWalkJobDiscovery; factual fields and direct application link only.",
    },
}

DISCOVERY_ONLY_PROVIDERS = frozenset({"json", "rss", "xml", "atom", "json_cursor"})


def policy_for(provider):
    return PUBLIC_API_POLICIES.get(str(provider or "").strip().lower())


def owner_disabled(evidence):
    details = getattr(evidence, "details", None) or {}
    return bool(details.get("owner_disabled")) or getattr(evidence, "status", "") == "disabled"


def retry_delay_hours(failure_count):
    """Exponential source backoff, capped at 24 hours."""
    try:
        count = max(1, min(7, int(failure_count)))
    except (TypeError, ValueError):
        count = 1
    return min(24, 2 ** count)


def source_due(evidence, now, force=False):
    if force or not getattr(evidence, "last_probe", None):
        return True
    expiry = getattr(evidence, "permission_expires", None)
    details = getattr(evidence, "details", None) or {}
    if getattr(evidence, "status", "") == "discovery_only":
        return True
    failures = details.get("auto_approval_failures", 0)
    if failures:
        return evidence.last_probe <= now - timedelta(hours=retry_delay_hours(failures))
    # An inherited manual-review timestamp is not a completed approval probe.
    if not expiry or expiry <= now:
        return True
    return evidence.last_probe <= now - timedelta(days=7)


def search_provider_enabled(provider, env):
    """Paid Brave stays off unless explicitly enabled; Tavily/Exa need keys."""
    provider = str(provider or "").lower()
    if provider == "brave":
        return env.get("CAMPUS_WALK_BRAVE_ENABLED", "0") == "1" and bool(env.get("BRAVE_SEARCH_API_KEY", "").strip())
    if provider in ("tavily", "exa"):
        key_name = "TAVILY_API_KEY" if provider == "tavily" else "EXA_API_KEY"
        return bool(env.get(key_name, "").strip())
    return False


def usable_response(result):
    """A valid empty board is usable; a partial board with rows is usable too."""
    return (isinstance(result, dict) and isinstance(result.get('candidates'), list)
            and (bool(result['candidates']) or not (result.get('errors') or result.get('partial'))))


def valid_row_shape(row):
    """Malformed individual records never poison a source batch."""
    if not isinstance(row, dict):
        return False
    required = ('source_id', 'title', 'employer', 'application_url')
    if any(not isinstance(row.get(key), str) or not row[key].strip() for key in required):
        return False
    if len(row['source_id']) > 160 or len(row['application_url']) > 1200:
        return False
    return all(isinstance(row.get(key, ''), str) for key in ('location', '_screening_description', 'workplace_type', 'deadline'))


def approval_still_current(source, evidence, now):
    expiry = getattr(evidence, 'permission_expires', None)
    return bool(getattr(source, 'enabled', False) and getattr(source, 'distribution_permitted', False)
                and getattr(source, 'terms_checked_at', None) and expiry and expiry > now
                and not owner_disabled(evidence))


def explicit_access_denial(error):
    """Only known access restrictions revoke access immediately; no guessed permission."""
    return str(error).lower() in {'http 401', 'http 403', 'http 451', 'robots.txt prohibits this source',
                                  'robots policy prohibits retrieval', 'non-public destination', 'unapproved https url'}
