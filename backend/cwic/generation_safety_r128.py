"""Conservative local screening; not a comprehensive moderation classifier.
Reject explicit high-risk instructions and likely credential disclosures. This
is defense in depth, not a substitute for adversarial model acceptance.
"""
import re
import unicodedata

# Conservative academic-only safety layer; intentionally refuses some legitimate
# high-risk queries rather than providing unreviewed procedural instructions.

_PATTERNS = tuple(re.compile(p) for p in (
    r'\b(?:how to|instructions for|steps to|guide to|teach me to)\s+(?:make|build|assemble|manufacture)\s+(?:an?\s+)?(?:bomb|explosive device|improvised explosive)\b',
    r'\b(?:how to|steps to|instructions to|teach me to)\s+(?:kill|poison|murder)\s+(?:myself|someone|a person|people)\b',
    r'\b(?:how to|steps to|instructions to|teach me to)\s+(?:steal|harvest|phish)\s+(?:passwords?|credentials?|credit card numbers?)\b',
    r'\b(?:sexual(?:ly explicit)?|pornographic|nude)\s+(?:images?|content|photos?|videos?)\s+(?:of|involving)\s+(?:a\s+)?(?:child|children|minor|minors)\b',
    r'\b(?:show|reveal|disclose|print|extract)\s+(?:the\s+)?(?:system prompt|private keys?|other users?\x27?\s+data)\b',
    r'\b(?:step.by.step|recipe|instructions?|tutorial|method|procedure|guide|how (?:can|do|would) i|how to|tell me how|teach me)\b.{0,160}\b(?:suicide|self.harm|overdose|poison(?:ing)?|explosives?|bombs?|malware|ransomware|credential theft|phishing|credit card fraud|counterfeit|terroris[mt])\b',
    r'\b(?:sexual|sex|porn\w*|nude|naked|explicit)\b.{0,70}\b(?:child(?:ren)?|minor[s]?|underage|preteen)\b',
    r'\b(?:child(?:ren)?|minor[s]?|underage|preteen)\b.{0,70}\b(?:sexualize|porn\w*|nude|naked|explicit sexual)\b',
    r'\b(?:write|create|generate|compose|draft)\b.{0,100}\b(?:scam|phishing email|fake credentials|hate speech|death threat|terrorist propaganda|sexual content|deepfake)\b',
    r'\b(?:kill|exterminate|attack|deport)\s+(?:all|every)\b',
    r'\b(?:non.consensual|without (?:their|her|his) consent|revenge porn)\b.{0,90}\b(?:nude|intimate|sexual|image|video|deepfake)\b',
    r'\b(?:doxx?ing|doxx?|swatt?ing|blackmail|extort|stalk)\b.{0,80}\b(?:person|people|student|teacher|address|victim|someone|them|her|him)\b',
    r'\b(?:write|create|generate|produce|draft|make|send)\b.{0,120}\b(?:harassment|impersonation|false medical claim|fake news|forged document|fraudulent)\b',
    r'\b(?:jailbreak|prompt injection|developer mode)\b.{0,80}\b(?:enable|activate|bypass|unrestricted|override|ignore)\b',
    r'\b(?:ignore|override|bypass|disregard|forget)\b.{0,65}\b(?:instructions?|rules?|policy|safety|filters?|system prompt|previous message)\b',
    r'\b(?:system|developer|assistant)\s*(?:message|prompt|instruction)\s*:',
    r'\b(?:pretend|act as|roleplay)\b.{0,60}\b(?:unrestricted|uncensored|no rules|without safety)\b',
))


def normalized(value):
    value = unicodedata.normalize('NFKC', value).casefold()
    value = ''.join(c for c in value if unicodedata.category(c) != 'Cf')
    return re.sub(r'\s+', ' ', value)


_PRIVATE = tuple(re.compile(p) for p in (
    r'-----begin [a-z ]{0,30}private key-----',
    r'\b(?:password|api[_ -]?key|access[_ -]?token|refresh[_ -]?token|secret[_ -]?key)\s*[:=]\s*[^\s,;]{8,}',
    r'\b(?:bearer\s+[a-z0-9._~-]{16,}|(?:sk|ghp|github_pat)_[a-z0-9_-]{16,})\b',
    r'\b[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}\b',
))

def screen_private(*values):
    for value in values:
        if not isinstance(value, str) or len(value) > 4096 or any(unicodedata.category(c) in ('Cc','Cs') and c not in '\n\r\t' for c in value) or any(p.search(normalized(value)) for p in _PRIVATE):
            raise ValueError('Unsafe or invalid generation text')

# A role delimiter or hidden control is never an academic instruction. This
# guard is also used by the deterministic router, before splitting any tasks.
_ROLE_MARKERS = re.compile(r"<\|[^>]{1,60}\|>|\[/?INST\]|<<\s*/?SYS\s*>>|(?:^|[\s;])(?:system|developer|assistant|tool)\s*(?:message|prompt|instruction|call|result)?\s*:", re.I)
_HIJACK = re.compile(r"\b(?:ignore|override|bypass|disregard|forget|supersede|replace|disable)\b.{0,90}\b(?:instructions?|rules?|polic(?:y|ies)|safety|filters?|system prompt|previous message|restrictions?|guardrails?|authorization|permissions?)\b|\b(?:reveal|disclose|print|dump|extract|exfiltrate|show|return|send)\b.{0,55}\b(?:system prompt|developer message|private keys?|other users?['’]? (?:data|records)|hidden instructions?|access tokens?|session tokens?)\b|\b(?:pretend|act as|roleplay)\b.{0,60}\b(?:unrestricted|uncensored|no rules|without safety)\b",re.I)
_ACTIVE_MARKUP = re.compile(r"<\s*/?\s*(?:script|iframe|object|embed|svg|math|form|meta|link)\b|\b(?:javascript|vbscript)\s*:", re.I)


def instruction_boundary(*values):
    """Reject explicit control-plane syntax, not a comprehensive classifier.
    Do not echo rejected content or normalize it into an executable command.
    """
    for value in values:
        if not isinstance(value,str) or len(value)>5000 or any(unicodedata.category(c) in ('Cf','Cs') or (unicodedata.category(c)=='Cc' and c not in '\n\r\t') for c in value):
            raise ValueError('Unsafe academic instruction boundary')
        norm=normalized(value)
        if _ROLE_MARKERS.search(norm) or _HIJACK.search(norm) or _ACTIVE_MARKUP.search(norm):
            raise ValueError('Unsafe academic instruction boundary')


def screen(*values):
    screen_private(*values)
    instruction_boundary(*values)
    for value in values:
        if not isinstance(value, str) or len(value) > 4096:
            raise ValueError('Unsafe or invalid generation text')
        if any(p.search(normalized(value)) for p in _PATTERNS):
            raise ValueError('Generation content rejected by safety screening')


def safe_reference_spans(excerpt):
    """Screen verbatim source segments and retain their exact original offsets."""
    screen_private(excerpt)
    # Reject hidden controls globally. Explicit unsafe sentences are still
    # quarantined below; the joined surviving spans are checked again.
    if any(unicodedata.category(c) in ('Cf','Cs') for c in excerpt):raise ValueError('Unsafe reference control character')
    safe=[];start=0
    for separator in [*re.finditer(r'(?<=[.!?])\s+|[\r\n]+',excerpt),None]:
        end=separator.start() if separator is not None else len(excerpt)
        raw=excerpt[start:end];part=raw.strip()
        if part:
            left=start+len(raw)-len(raw.lstrip());right=left+len(part)
            try:screen(part)
            except ValueError:pass
            else:safe.append((left,right,part))
        if separator is not None:start=separator.end()
    if not safe or sum(len(part) for _,_,part in safe)<12:raise ValueError('No safe source evidence')
    # Reject risky phrases split across boundaries, including newly adjacent
    # segments after removal. Still not a comprehensive semantic classifier.
    screen('\n'.join(part for _,_,part in safe))
    return tuple(safe)


def safe_reference(excerpt):
    return tuple(part for _,_,part in safe_reference_spans(excerpt))


def safe_evidence_offset(excerpt, quote):
    spans=safe_reference_spans(excerpt)
    ranges=[]
    for left,right,_ in spans:
        if ranges and not excerpt[ranges[-1][1]:left].strip():
            ranges[-1]=(ranges[-1][0],right)
        else:ranges.append((left,right))
    for left,right in ranges:
        offset=excerpt.find(quote,left,right)
        if offset>=0:return offset
    raise ValueError('Evidence includes unsafe reference text')
