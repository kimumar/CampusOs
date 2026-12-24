"""Pure backlog admission and evidence rules; never authorizes publication."""
import re
from datetime import timedelta

# Whole role-location labels only, not foreign or ambiguous market mentions.
CONFIRMED_LOCATION = re.compile(r"(?:fully )?remote\s*[-–—,:/]\s*(?:worldwide|global|africa|west africa|nigeria)|(?:worldwide|global|africa|west africa|nigeria)\s*[-–—,:/]?\s*(?:fully )?remote",re.I)
def explicit_remote_location(location):
    return bool(CONFIRMED_LOCATION.fullmatch(str(location or '').strip()))

URGENT=frozenset(('evidence_sufficient','pay_unconfirmed','unclassified_legacy','beginner_evidence_missing'))
def recovery_lane(reason,ordinary):
    return 0 if ordinary and reason in URGENT else 1 if ordinary else None

def unchanged_retry_due(streak, last):
    # An unchanged assessment is not a permanent exclusion. Fresh feed ingestion
    # can still reassess immediately. Failed/unmatched fetches do not count here.
    return last+timedelta(hours=min(72,6*2**min(max(streak-1,0),4)))

def source_selection_cap(budget):
    # At most one useful wave of detail checks plus a bounded allowance for rows
    # screened locally. Prevent 300 selections against a 12-request link budget.
    return min(300,max(24,2*budget))

def definite_closed_error(exc):
    return str(exc) in ('HTTP 404','HTTP 410')

# A complete, standalone restriction explicitly permitting Nigerians is not an
# unknown foreign restriction. Keep every other clause for conflict detection.
LOCAL_SCOPE = re.compile(r"(?:only (?:applicants|candidates|residents) (?:in|from) nigeria (?:may apply|are eligible|are welcome)|(?:applicants|candidates) must (?:reside|live|be based|be located) in nigeria|(?:applicants|candidates) in nigeria only|(?:eligible (?:countries|locations)|hiring (?:countries|locations))\s*:\s*nigeria)\.?",re.I)
def restriction_text(description):
    parts=re.split(r'(?<=[.!?])\s+|\n|;',str(description or ''))
    return ' '.join(part for part in parts if not LOCAL_SCOPE.fullmatch(part.strip()))

def explicit_nigeria_scope(description):
    return any(LOCAL_SCOPE.fullmatch(part.strip()) for part in re.split(r'(?<=[.!?])\s+|\n|;',str(description or '')))
