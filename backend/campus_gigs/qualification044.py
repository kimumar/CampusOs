"""Conservative evidence extraction; no employment-type inference or generated facts."""
import re
# A salary disclosure statement is not a statement that the role is unpaid.
PAY = re.compile(r'\b(?:salary (?:is )?(?:commensurate with|based on|dependent on) (?:experience|qualifications)|(?:competitive|base|fixed|starting|basic|gross|net) salary|salary (?:and benefits|package|will be paid)|(?:monthly|weekly|annual|hourly) (?:wage[s]?|compensation|remuneration|stipend)|(?:paid|compensated) (?:internship|apprenticeship|contract|assignment|project|position|role|opportunity)|(?:payment|paid|compensation) (?:on a per|per) (?:task|hour|project|assignment|word)|(?:we (?:offer|provide|pay)|you (?:will receive|will earn)) (?:a |an )?(?:salary|stipend|hourly wage|base salary))\b',re.I)
NEG = re.compile(r'\b(?:unpaid|not paid|without pay|no (?:salary|pay|compensation|stipend|remuneration)|commission[- ]only|volunteer (?:role|position|opportunity)|uncompensated|self[- ]funded)\b',re.I)
# Restrict relaxation to an explicitly optional experience phrase; do not remove mandatory requirements.
OPTIONAL = re.compile(r'\b(?:[3-9]|[1-9]\d)\s*(?:\+|(?:-|–|to)\s*\d+)?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:relevant\s+|professional\s+|work\s+|industry\s+)?experience\s+(?:is\s+)?(?:preferred|desirable|advantageous|a plus|an advantage|not required)\b',re.I)
MANDATORY = re.compile(r'\b(?:minimum|at least|required|mandatory|must|essential)\b',re.I)
ASSISTANT = re.compile(r'^((?:personal |executive |administrative )?assistant\s+to\s+(?:the\s+)?)(?:senior\s+)?(?:manager|director|head of|lead)\b',re.I)
BEGINNER = re.compile(r'\b(?:fresh graduates? (?:are )?(?:encouraged|eligible|invited) to apply|(?:no|zero) (?:previous|professional|prior) experience (?:is )?(?:required|needed)|no experience necessary|(?:entry[- ]level|junior) (?:position|role|opportunity)|(?:experience|prior experience) (?:is )?(?:not required|not necessary)|recent graduates? (?:are )?(?:welcome|encouraged to apply))\b',re.I)

def pay(title,desc,baseline):
    # A disclosure statement is not a statement of nonpayment. Remove only the
    # narrow phrase before checking explicit unpaid language elsewhere.
    clean=lambda value:re.sub(r'\bno (?:salary|pay|compensation|stipend|remuneration) (?:information|details|range|figure|amount)(?: (?:is|are))? (?:provided|disclosed|listed|specified|available|published)\b','compensation not disclosed',value,flags=re.I)
    title,desc=clean(title),clean(desc)
    # Evaluate bounded individual clauses. Never use an applicant's requested
    # salary or a hypothetical amount as an employer compensation offer.
    text=title+'\n'+desc
    paid=[];unpaid=False; amounts=set()
    for clause in re.split(r'[\n;!?]+|(?<!\d)\.(?!\d)',text[:30000]):
        clause=clause.strip()
        if not clause:continue
        # "No paid work experience required" does not describe compensation.
        if re.search(r'\b(?:paid work experience|salary history|salary expectations?|expected salary|desired salary|previous salary|prior salary)\b',clause,re.I):continue
        d,e=baseline('',clause)
        if d=='unpaid' or NEG.search(clause):unpaid=True;continue
        if re.search(r'\b(?:may|might|potential|not guaranteed|if funded|subject to funding|not paid|not offered|not provided|not disclosed|not specified|not guaranteed|no stipend|no salary|no pay|example)\b',clause,re.I):continue
        if d=='paid' and e:
            paid.append(e)
            # Only explicit currency amounts; distinct amounts across separate
            # clauses need review rather than choosing one as a salary.
            found=tuple(re.findall(r'(?:₦|\$|€|£|\b(?:USD|NGN|GBP|EUR)\s*)\s*\d[\d,.]*',clause,re.I))
            if found:amounts.add(found)
        elif (m:=PAY.search(clause)) and not re.search(r'\b(?:no|not|without|if)\b',clause,re.I):paid.append(m.group(0))
    if (unpaid and paid) or len(amounts)>1:return 'conflict',''
    if unpaid:return 'unpaid',''
    if paid:return 'paid',paid[0]
    return 'unconfirmed',''

def experience_text(desc):
    def replace(m):
        start=max(desc.rfind('.',0,m.start()),desc.rfind(';',0,m.start()),desc.rfind('\n',0,m.start()))+1
        if MANDATORY.search(desc[start:m.start()]):return m.group(0)
        return 'optional experience preference'
    return OPTIONAL.sub(replace,desc)

def evaluation_row(row,desc):
    title=row['title']
    # Only assistant-to constructions; do not alter actual title stored for the student.
    title=ASSISTANT.sub(lambda m:m.group(1)+'supervisor',title)
    return {**row,'title':title,'description':experience_text(desc)}
