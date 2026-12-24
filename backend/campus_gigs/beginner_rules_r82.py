"""Evidence recovery for complete employer requirements, not invented experience.
A complete skills-only requirements section is a potential early-career match;
no statement that the employer guarantees eligibility is made.
"""
import re
from html.parser import HTMLParser

HEADER=re.compile(r"^(?:minimum |essential |required |basic |job )?(?:requirements|qualifications|skills(?: and qualifications)?|what (?:you(?: will)? need|we(?: are|'re) looking for)|who you are|your profile|what you bring|what you will bring|candidate profile|person specification|about you|eligibility criteria)\s*:?\s*$",re.I)
# Never infer a beginner from an omitted quantity of required experience.
BARRIER=re.compile(r'\b(?:experience(?:d)?|track record|professional background|expertise|proficiency at senior level|seasoned|advanced level|mid[- ](?:level|career)|leadership experience|years?|months?|licen[cs]ed|certified professional|postgraduate|master[\'’s]* degree|ph\.?d\.?|doctorate|chartered)\b',re.I)
SKILLS=re.compile(r'\b(?:knowledge|familiarity|understanding|skills?|ability|degree|diploma|certificate|communication|computer|literacy|fluent|fluency|portfolio|coursework|proficiency|willingness|attention to detail|reliab(?:le|ility)|teamwork|qualification|education|school|bachelor|hnd|ond|ssce|gcse|language|high school)\b',re.I)
STOP=re.compile(r'^(?:benefits|perks|salary|compensation|how to apply|application process|about (?:us|the company)|responsibilities|duties|what we offer|what you will do|preferred(?: qualifications| skills)?|nice to have|equal opportunity|other jobs|related jobs)\s*:?$',re.I)
OTHER_BARRIER=re.compile(r'\b(?:must have|minimum|required|essential|demonstrated|proven|strong)\s+(?:\w+\s+){0,6}(?:experience|track record|expertise|professional background)\b|\b(?:experience|track record|expertise|professional background)\s+(?:\w+\s+){0,5}(?:required|essential|mandatory|necessary)\b',re.I)

def requirements_without_experience(text):
    """Use explicit, multi-item qualification sections only; missing/truncated text is not evidence."""
    text=str(text or '')
    if len(text)<120 or len(text)>=10000 or OTHER_BARRIER.search(text):return False
    lines=[re.sub(r'^\s*[-•▪*]+\s*','',x).strip() for x in text.splitlines() if x.strip()]
    sections=[];section=None
    for line in lines:
        if HEADER.fullmatch(line):
            section=[];sections.append(section);continue
        if STOP.fullmatch(line):section=None;continue
        if section is not None:section.append(line)
    if any(BARRIER.search(line) for sec in sections for line in sec):return False
    for sec in sections:
        if 2<=len(sec)<=24 and sum(len(x) for x in sec)>=40 and all(8<=len(x)<=350 and SKILLS.search(x) and not BARRIER.search(x) for x in sec):
            return True
    return False

class VisibleVacancy(HTMLParser):
    # Only visible, title-bound main/article text may support qualification.
    # Conservative stack recovery discards unmatched hidden regions rather than
    # promoting their contents into visible evidence.
    VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
    BLOCK={'h1','h2','h3','h4','p','li','br','div','section'}
    OMIT={'script','style','nav','header','footer','aside','template','noscript','svg','iframe','dialog'}
    def __init__(self):
        super().__init__(convert_charrefs=True);self.stack=[];self.heading=False;self.headings=[];self.parts=[];self.current=[];self.invalid=False
    def visible(self):return not self.invalid and any(t in ('main','article') for t,_ in self.stack) and not any(h for _,h in self.stack)
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);style=re.sub(r'\s+','',str(a.get('style','')).lower());classes=set(str(a.get('class','')).lower().split())
        hidden=tag in self.OMIT or 'hidden' in a or 'inert' in a or str(a.get('aria-hidden','')).lower()=='true' or bool(classes&{'hidden','d-none','sr-only','visually-hidden'}) or 'display:none' in style or 'visibility:hidden' in style
        if tag not in self.VOID:
            if len(self.stack)>=200:self.invalid=True;return
            self.stack.append((tag,hidden))
        if hidden or not self.visible():return
        if tag=='h1':self.heading=True;self.current=[]
        if tag in self.BLOCK:self.parts.append('\n')
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in self.VOID:self.handle_endtag(tag)
    def handle_endtag(self,tag):
        if tag in self.VOID:return
        index=next((i for i in range(len(self.stack)-1,-1,-1) if self.stack[i][0]==tag),None)
        if index is None:return
        if any(h for _,h in self.stack[index+1:]):self.invalid=True
        if self.visible():
            if tag=='h1' and self.heading:self.headings.append(' '.join(' '.join(self.current).split()));self.heading=False
            if tag in self.BLOCK:self.parts.append('\n')
        del self.stack[index:]
    def handle_data(self,data):
        if self.visible():
            self.parts.append(data)
            if self.heading:self.current.append(data)

def visible_vacancy_text(raw,title):
    if not isinstance(raw,bytes) or len(raw)>2*1024*1024:return None
    p=VisibleVacancy();p.feed(raw.decode('utf-8','replace'))
    normalize=lambda x:' '.join(re.findall(r'\w+',str(x).casefold()))
    if p.invalid or any(h for _,h in p.stack) or len(p.headings)!=1 or normalize(p.headings[0])!=normalize(title):return None
    lines=[' '.join(x.split()) for x in ''.join(p.parts).splitlines() if x.strip()]
    text='\n'.join(lines)
    if not 100<=len(text)<10000 or not any(HEADER.fullmatch(x) for x in lines):return None
    if re.search(r'(?im)^\s*(?:other|related|similar|recommended) (?:jobs|vacancies|positions|openings)\s*:?$',text):return None
    return text
