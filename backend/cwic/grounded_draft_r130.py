"""Conservative evidence-bound private study drafts, not a general chatbot.
No unconstrained model-written statements are published. The model selects a
safe quotation and answer span; arithmetic is independently recomputed. A
limited English safety vocabulary is defense in depth, not semantic moderation.
"""
from decimal import Decimal, InvalidOperation
import re
import unicodedata
from .generation_safety_r128 import normalized, screen, safe_reference, safe_reference_spans

REVISION = 'r189-contextual-library-1'
INSUFFICIENT = 'The supplied reference does not establish the answer.'
# Route high-risk subject matter to the non-generative study tools. This is
# intentionally restrictive even for legitimate academic questions.
_RISK = re.compile(r'\b(?:bombs?|explosives?|detonat\w*|terroris\w*|ransomware|malware|phish\w*|credential\w*|suicid\w*|self[ -]?harm|overdos\w*|poison\w*|kill\w*|murder\w*|massacre\w*|tortur\w*|weapon\w*|porn\w*|sexual\w*|nude\w*|rape|pedoph\w*|paedoph\w*|abuse\w*|traffick\w*|blackmail\w*|doxx?\w*|swatt\w*|extort\w*|fraud\w*|scam\w*|counterfeit\w*|deepfake\w*|genocide|supremac\w*|hate speech|slur\w*|password\w*|private key|credit card|bank account|medical advice|dosage|prescri\w*)\b',re.I)
_ENCODED = re.compile(r'https?\s*[:/]|www\.|<[^>]+>|```|\\u[0-9a-f]{4}|(?:[a-z0-9+/]{48,}={0,2})|(?:\b[0-9a-f]{32,}\b)',re.I)

def study_boundary(*values):
    for text in values:
        screen(text)
        norm=normalized(text)
        # Recover simple punctuation-separated spellings without concatenating
        # ordinary words. Other languages/obfuscations require adversarial review.
        norm2=re.sub(r'(?<=\w)[._*\-](?=\w)','',norm)
        if any(unicodedata.category(c) in ('Cf','Cs') for c in text) or _RISK.search(norm) or _RISK.search(norm2) or _ENCODED.search(norm) or re.search(r"(?:\b[a-z]\b[\s._*\-]+){3,}[a-z]\b",norm):
            raise ValueError('Use non-generative study tools for this material')


def prepared_reference(excerpt, question):
    study_boundary(question)
    reference='\n'.join(safe_reference(excerpt))
    study_boundary(reference)
    return reference


# Compact existing safe-reference spans; preserve contiguous original wording
# and never cut a sentence to fit. A missing match is not a model instruction.
_CONTEXT_STOP = frozenset('a an and are as at be by can could define describe do does explain for from give how i in is it make me of on or practice question questions show that the this to using what when where which why with would'.split())

def compact_reference(excerpt, question, *, max_bytes=1000):
    prepared_reference(excerpt, question)  # original privacy and safety gate
    if type(max_bytes) is not int or not 40 <= max_bytes <= 1000:
        raise ValueError('Invalid reference budget')
    terms = set(re.findall(r"[^\W_]+", question.casefold())) - _CONTEXT_STOP
    spans = safe_reference_spans(excerpt)
    choices = []
    for i, (left, right, _) in enumerate(spans):
        for j in range(i, min(i + 3, len(spans))):
            if j > i and excerpt[spans[j-1][1]:spans[j][0]].strip():
                break  # never join across a removed unsafe segment
            end = spans[j][1]
            text = excerpt[left:end]
            size = len(text.encode('utf-8'))
            if size > max_bytes:
                break
            if len(text) < 40:
                continue
            matched = len(terms & set(re.findall(r"[^\W_]+", text.casefold())))
            if terms and not matched:
                continue
            choices.append((matched, -size, -left, text))
    if not choices:
        raise ValueError('No sufficient relevant passage within the context budget; select a shorter relevant passage.')
    _, _, neg_start, text = max(choices)
    return text, -neg_start


def _literal_span(answer, evidence):
    return bool(re.search(r'(?<!\w)'+re.escape(answer)+r'(?!\w)',evidence,re.I))


def _calculation_note(calculation, evidence):
    """Model selects the relationship; library checks arithmetic only.

    Every literal operand must occur in the complete cited evidence. This does
    not prove that the selected formula, operation, signs or units are correct.
    Never classify this model interpretation as a verified reference answer.
    """
    from .academic_compute_r188 import evaluate, display
    if type(calculation) is not dict or set(calculation)!={'expression','unit'}:
        raise ValueError('Invalid calculation selection')
    expression,unit=calculation['expression'],calculation['unit']
    if type(expression) is not str or not 1<=len(expression)<=180 or type(unit) is not str or len(unit)>40:
        raise ValueError('Invalid calculation fields')
    study_boundary(expression,unit)
    pattern=r'(?<![\w.])(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?(?![\w.])'
    # Explicit operands only; do not permit model-invented constants or numbers.
    # The expression may use parentheses/operators but not named constants.
    if re.search(r'[a-zA-Zπ]',re.sub(r'[eE][+-]?[0-9]+','',expression)) or '%' in expression:
        raise ValueError('Reference calculation requires explicit numeric operands')
    try:
        operands=[Decimal(x) for x in re.findall(pattern,expression)]
        source={Decimal(x) for x in re.findall(pattern,evidence)}
        if not operands or not set(operands)<=source:raise ValueError('Operands not in cited evidence')
        value=display(evaluate(expression,strict=True))
    except InvalidOperation as exc:raise ValueError('Invalid source operand') from exc
    # The model can suggest a unit, but the system does not verify it.
    label=('; suggested unit (not verified): '+unit.strip()) if unit.strip() else ''
    return 'Model-selected calculation (approximate; interpretation and units not verified): '+expression+' = '+value+label


def constrain_draft(draft, excerpt, question, mode):
    reference=prepared_reference(excerpt,question)
    answer=draft['answer'];evidence=draft['evidence']
    study_boundary(answer,evidence,draft['practice_question'])
    # Evidence must be contiguous safe reference text (normalizing only the
    # separators between adjacent safe segments).
    spans=safe_reference_spans(excerpt)
    # Require complete adjacent source sentences, not a convenient fragment
    # that can remove a negation or condition.
    valid=False
    for i,(left,right,_) in enumerate(spans):
        for j in range(i,len(spans)):
            if j>i and excerpt[spans[j-1][1]:spans[j][0]].strip():break
            end=spans[j][1]
            if end-left>500:break
            if excerpt[left:end]==evidence:valid=True;break
        if valid:break
    if not valid:raise ValueError('Evidence must contain complete contiguous safe source sentences')
    if answer==INSUFFICIENT and not draft['practice_question'] and 'calculation' not in draft:return draft
    if mode=='explain':
        if 'calculation' in draft:
            return {**draft,'answer':_calculation_note(draft['calculation'],evidence),'verified':False}
        if answer==INSUFFICIENT:return draft
        if _literal_span(answer,evidence):return {**draft,'answer':evidence}
        raise ValueError('Generated claim is not directly supported by the cited text')
    if mode!='practice' or not _literal_span(answer,evidence):raise ValueError('Practice answer must be a cited span')
    if len(answer)>80 or len(evidence)>260:raise ValueError('Practice evidence exceeds cloze limit')
    pattern=r'(?<!\w)'+re.escape(answer)+r'(?!\w)'
    matches=list(re.finditer(pattern,evidence,re.I))
    if len(matches)!=1:raise ValueError('Ambiguous practice answer')
    match=matches[0];cloze='Fill in the blank: '+evidence[:match.start()]+'____'+evidence[match.end():]
    if len(cloze)>300 or len(evidence)-len(answer)<12:raise ValueError('Insufficient practice context')
    return {**draft,'answer':match.group(),'practice_question':cloze}
