"""Evidence-grounded contextual qualification. No model calls or inferred salary.
Only derived rule identifiers are persisted, never source excerpts or full descriptions.
"""
import re
import unicodedata

VERSION = '056.07G-R82'

def normal(value):
    s = unicodedata.normalize('NFKC', str(value or '')).casefold()
    return re.sub(r'[^\S\n]+', ' ', s.translate(str.maketrans({'–':'-', '—':'-', '’':"'", '。':'.', '；':';', '！':'!', '？':'?'})))

# Each expression identifies explicit language, not merely a country or generic training perk.
BEGIN = {
 'expanded_r82': r'\b(?:experience\s*[:\-]\s*(?:not required|none|no experience|zero|0)(?=\s|[.,;]|$)|(?:minimum|required|previous|prior|professional|relevant) experience (?:is )?(?:not required|not necessary|not essential|optional)|(?:professional|work|industry|relevant|prior) experience (?:is )?(?:a plus|desirable but not essential|desirable but not required|preferred but not mandatory)|(?:experience|work experience) (?:is )?(?:preferred|desirable) (?:but|though) (?:not required|not essential|not mandatory)|(?:undergraduates?|students?|fresh graduates?|school leavers?) (?:are )?(?:encouraged|invited|eligible) to apply|(?:career changers|returners|first[- ]time applicants) (?:are )?(?:welcome|encouraged to apply)|(?:academic|personal|volunteer|internship|coursework|bootcamp) experience (?:is )?(?:accepted|counts)|(?:no prior|no previous) experience (?:needed|required) for this (?:position|role|job))\b',
 'explicit_beginner_r81': r'\b(?:(?:no|zero) (?:prior |previous |relevant |professional |work )?experience (?:is )?(?:required|needed|necessary)|(?:minimum|required) experience\s*[:\-]\s*(?:none|0 (?:years?|months?))|(?:recent|fresh|new) graduates? (?:are )?(?:welcome to apply|eligible to apply)|(?:students?|graduates?) with (?:little or no|no prior) experience (?:are )?(?:welcome|eligible)|(?:we|employer) (?:will )?consider (?:applicants?|candidates?) without (?:prior |professional |work )?experience)\b',
 'explicit_beginner_r79': r'\b(?:no (?:prior |previous |professional )?experience (?:is )?(?:required|necessary|needed) to apply|(?:we|this role) (?:welcome|welcomes) (?:candidates|applicants) (?:with little or no|without prior) (?:work |professional )?experience|applicants with (?:0|zero) (?:to|[-]) (?:1|2|one|two) years of (?:work |professional )?experience (?:are )?(?:welcome|eligible)|(?:recent|fresh) graduates? (?:are )?encouraged to apply|open to applicants at the start of their careers)\b',
 'early_career056c': r'\b(?:newly qualified (?:graduates?|applicants?|candidates?)|recently graduated (?:applicants?|candidates?)|fresh graduates? (?:are )?(?:eligible|invited|welcome)|(?:entry|junior)[- ]level (?:position|vacancy|opening|opportunity|role)|no (?:minimum|professional|commercial|industry|relevant|previous|prior) experience (?:needed|required|necessary|expected)|experience (?:is )?(?:a bonus|a plus|preferred but not required|not a prerequisite)|(?:training|apprenticeship) (?:provided|available) for (?:new starters|graduates|beginners)|(?:academic|personal|portfolio|university) projects (?:count as|accepted as) (?:relevant )?experience|suitable for (?:recent graduates|new graduates|career starters)|0 years (?:of )?(?:work |professional )?experience)\b',
 'explicit_beginner055j': r'\b(?:no (?:prior |previous )?work history (?:is )?(?:required|needed)|(?:academic|university|college) projects (?:are )?accepted in lieu of (?:professional |work )?experience|we welcome applicants with no (?:prior |previous )?experience|no minimum experience (?:is )?required|applicants with zero (?:work |professional )?experience (?:are )?welcome)\b',
 'explicit_beginner055': r'\b(?:no work experience (?:is )?required|no prior employment (?:is )?required|first[- ]time job seekers? welcome|applicants without work experience (?:are )?welcome|we welcome recent graduates|open to recent university graduates|fresh graduates are encouraged to apply|no industry experience (?:is )?needed)\b',
 'early_career': r'\b(?:early[- ]career|first (?:professional |career )?(?:role|job)|career starters?|starting (?:your|their) career|new to the (?:field|industry|workforce)|recent graduates?|new graduates?|freshers?|school leavers?|graduate[- ]level|graduate (?:scheme|program(?:me)?|rotation|opportunit(?:y|ies))|graduate intake|students? welcome|graduates? welcome|no (?:formal |relevant |professional |previous |prior )?experience (?:is )?(?:necessary|required|needed)|without (?:prior |previous |professional )?experience|experience (?:is )?not (?:essential|necessary|required)|open to (?:beginners?|freshers?|students?|graduates?)|(?:entry|associate)[- ]level)\b',
 'fr': r'\b(?:débutants? (?:acceptés?|bienvenus?)|sans expérience(?: professionnelle)? (?:requise|nécessaire)|aucune expérience (?:requise|nécessaire)|jeunes diplômés? (?:acceptés?|bienvenus?)|premier emploi)\b',
 'de': r'\b(?:berufseinsteiger(?:innen)? (?:willkommen|geeignet)|keine berufserfahrung (?:erforderlich|notwendig)|ohne berufserfahrung|quereinsteiger(?:innen)? willkommen|absolventen willkommen)\b',
 'es': r'\b(?:sin experiencia (?:previa|laboral|necesaria)|no se requiere experiencia|recién graduados? (?:bienvenidos?|aceptados?)|primer empleo|nivel inicial)\b',
 'pt': r'\b(?:sem experiência (?:prévia|profissional)|não (?:é )?necessária experiência|não (?:é )?exigida experiência|recém[- ]formados? (?:bem[- ]vindos?|aceitos?)|primeiro emprego|nível inicial)\b',
 'it': r'\b(?:nessuna esperienza richiesta|senza esperienza pregressa|neolaureati benvenuti|prima esperienza lavorativa)\b',
 'nl': r'\b(?:geen werkervaring vereist|starters welkom|pas afgestudeerden welkom)\b',
 'pl': r'\b(?:bez doświadczenia|doświadczenie nie jest wymagane|absolwenci mile widziani)\b',
 'tr': r'\b(?:deneyim gerekmiyor|tecrübe gerekmiyor|yeni mezunlar başvurabilir)\b',
 'zh': r'无需(?:工作)?经验|无经验(?:要求|可申请|者可申请)|接受应届毕业生|欢迎应届毕业生|应届生可申请',
 'ja': r'未経験(?:歓迎|可|ok)|経験不問|新卒歓迎|新卒可',
 'ko': r'신입\s*(?:환영|지원\s*가능)|경력\s*무관|경력\s*불필요',
 'ar': r'لا (?:يشترط|يتطلب) (?:وجود )?خبرة|بدون خبرة|حديثي التخرج مرحب بهم',
 'ru': r'\b(?:без опыта работы|опыт работы не требуется|выпускники приветствуются)\b',
 'id': r'\b(?:tanpa pengalaman kerja|pengalaman tidak diperlukan|lulusan baru dipersilakan)\b',
}
# Affirmative, role-specific arrangement. Generic "remote team" is not sufficient.
REMOTE = {
 'en056c': r'\b(?:this (?:job|role|position) (?:is|will be) (?:entirely|completely) remote|(?:workplace|work location|location|working arrangement)\s*[:\-]\s*(?:remote only|fully remote|work from home|100\s*% remote)|this (?:job|role|position) requires no office attendance|all work (?:is|will be) performed remotely)\b',
 'en055j': r'\b(?:this (?:role|job|position) is performed entirely from home|work location\s*:\s*fully remote)\b',
 'en': r'\b(?:fully remote (?:job|role|position)|(?:this|the) (?:job|role|position) is fully remote|100\s*%\s*remote|remote[- ]first (?:role|position|job)|(?:role|position|job|work arrangement|work model)\s*[:\-]\s*(?:fully |100\s*% )?remote|this (?:role|position|job) (?:can be performed|is performed) (?:entirely )?remotely|work (?:entirely |exclusively )from home|fully distributed (?:role|position))\b',
 'fr': r'\b(?:poste (?:en )?(?:100\s*%\s*)?télétravail|télétravail intégral|travail entièrement à distance)\b',
 'de': r'\b(?:100\s*%\s*remote|vollständig im homeoffice|vollständig remote|stelle im homeoffice)\b',
 'es': r'\b(?:puesto (?:100\s*%\s*)?remoto|trabajo completamente remoto|modalidad\s*:\s*remota)\b',
 'pt': r'\b(?:vaga (?:100\s*%\s*)?remota|trabalho totalmente remoto|modalidade\s*:\s*remoto)\b',
 'it': r'\b(?:lavoro completamente da remoto|posizione totalmente da remoto)\b',
 'nl': r'\b(?:volledig op afstand|100\s*% thuiswerken)\b',
 'pl': r'\b(?:w pełni zdalna|praca całkowicie zdalna)\b',
 'tr': r'\b(?:tamamen uzaktan|tam zamanlı uzaktan çalışma)\b',
 'zh': r'全远程(?:工作|岗位)|完全远程(?:工作|办公)|100\s*%\s*远程',
 'ja': r'完全(?:在宅|リモート)|フルリモート',
 'ko': r'완전\s*원격\s*근무|100\s*%\s*재택\s*근무',
 'ar': r'العمل عن بعد بالكامل|وظيفة عن بعد بالكامل',
 'ru': r'\b(?:полностью удаленная работа|полностью удалённая работа)\b',
 'id': r'\b(?:sepenuhnya jarak jauh|bekerja sepenuhnya dari rumah)\b',
}
WORLD = {
 'en056c': r'\b(?:applications? (?:are )?(?:welcome|accepted|invited) from (?:anywhere in the world|any country|all countries|every country)|we (?:accept|welcome|consider) (?:applicants?|candidates?) from (?:all countries|any country|anywhere in the world)|no country restrictions on (?:applicants?|candidates?|hiring)|open to (?:applicants?|candidates?) (?:worldwide|globally))\b',
 'en': r'\b(?:applicants?|candidates?|contractors?|talent)\s+(?:from|in)\s+(?:all countries|any country|anywhere in the world)\s+(?:are )?(?:welcome|eligible|accepted|invited)|\b(?:hiring|applications accepted)\s+(?:from )?(?:any country|all countries|anywhere in the world)\b',
 'fr': r'\b(?:candidatures? (?:acceptées?|ouvertes?) (?:de|à) tous les pays|candidats? du monde entier (?:acceptés?|bienvenus?))\b',
 'de': r'\b(?:bewerbungen aus allen ländern willkommen|bewerber aus allen ländern willkommen)\b',
 'es': r'\b(?:se aceptan candidatos de cualquier país|candidaturas de todos los países|candidatos de todo el mundo bienvenidos)\b',
 'pt': r'\b(?:candidatos de qualquer país são aceitos|aceitamos candidatos de todos os países)\b',
 'zh': r'接受全球(?:各地)?申请者|不限申请人所在国家|全球求职者均可申请',
 'ja': r'全世界からの応募(?:歓迎|可能)|応募者の居住国不問',
 'ko': r'전 세계 지원자\s*(?:환영|지원 가능)|국가 제한 없이 지원 가능',
 'ar': r'نقبل المتقدمين من جميع الدول|المتقدمون من جميع أنحاء العالم مرحب بهم',
}
# Foreign-only terms / arrangement conflicts are conservative holds unless explicit exclusion is clear.
RESTRICT = r'\b(?:only (?:in|from|for)|restricted to|must (?:reside|live|be based|be located)|work authori[sz]ation|visa sponsorship|right to work|eligible countries|countries only|residents only|citizens only|residency required|nur in|wohnsitz|ausschließlich|uniquement|résider|résidence obligatoire|solo en|únicamente|residir|somente|apenas|residência|solo per|uitsluitend|wyłącznie|только|yalnızca|hanya)\b|仅限|只限|不接受全球|不接受海外|不欢迎海外|国内申请者限定|必须居住|居住者限定|国内限定|海外からの応募不可|国外応募不可|在住必須|국내 거주|해외 지원 불가|거주 필수|فقط|يشترط الإقامة'
NONREMOTE = r'\b(?:hybrid|on[- ]?site|in[- ]office|office attendance|office days|not (?:fully )?remote|remote (?:work )?(?:not available|not offered)|no remote work|présentiel|hybride|vor ort|hybridarbeit|presencial|híbrido|híbrida|in sede|ibrido|hybride|stacjonarna|hibrit|очно|гибрид|wfo)\b|非(?:全)?远程|现场办公|混合办公|出社必須|出社あり|ハイブリッド|출근 필수|하이브리드|حضوري|هجين'
UNPAID = r'\b(?:unpaid|without pay|no compensation|no salary|not remunerated|non rémunéré[e]?|sans rémunération|unbezahlt|sin remuneración|no remunerad[oa]|não remunerad[oa]|sem remuneração|non retribuito|onbetaald|bez wynagrodzenia|ücretsiz staj|неоплачиваем[а-я]*|tanpa bayaran)\b|无薪|无偿|無給|무급|بدون أجر|غير مدفوع'
ADVANCED = r'\b(?:senior|principal|director|head of|staff engineer|lead engineer|manager|phd|doctorate|senior[- ]level|expert[- ]level|seniorität|leitend|directeur|directrice|responsable senior|gerente|diretor|jefe de|sênior|seniorowy|руководитель)\b|高级(?:工程师|经理|主管)|资深|總監|シニア|上級|부장|수석|مدير|خبير'
NEGATIVE = r'\b(?:not (?:an? )?(?:entry[- ]level|junior|for beginners)|no (?:fresh |recent )?graduates|graduates? (?:not eligible|need not apply)|not suitable for (?:beginners|graduates)|experienced (?:applicants|professionals) only|not open to students|kein berufseinsteiger|débutants? refusés?|no se aceptan principiantes)\b|不接受应届|未経験不可|신입 불가'
# Additional language-specific evidence, intentionally narrow; explicit restrictions still win.
BEGIN.update({
 'vi':r'không yêu cầu kinh nghiệm|chấp nhận sinh viên mới tốt nghiệp',
 'hi':r'अनुभव आवश्यक नहीं|नए स्नातक आवेदन कर सकते हैं',
 'sw':r'uzoefu hauhitajiki|wahitimu wapya wanakaribishwa',
 'sv':r'\b(?:ingen erfarenhet krävs|nyutexaminerade välkomna)\b',
 'uk':r'\b(?:без досвіду роботи|досвід роботи не обов\x27язковий)\b',
})
REMOTE.update({
 'vi':r'làm việc từ xa hoàn toàn|100\s*%\s*từ xa',
 'hi':r'पूरी तरह रिमोट|पूर्णतः दूरस्थ कार्य',
 'sw':r'kazi ya mbali kikamilifu',
 'sv':r'\b(?:helt på distans|100\s*%\s*distansarbete)\b',
 'uk':r'\b(?:повністю дистанційна робота|повністю віддалена робота)\b',
})
WORLD.update({
 'it':r'\b(?:candidature da tutti i paesi accettate|candidati di tutto il mondo benvenuti)\b',
 'nl':r'\b(?:sollicitanten uit alle landen welkom)\b',
 'sv':r'\b(?:sökande från alla länder välkomna)\b',
 'vi':r'chấp nhận ứng viên từ mọi quốc gia',
 'sw':r'waombaji kutoka nchi zote wanakaribishwa',
})
# Do not treat foreign negative restrictions as affirmative eligibility.
RESTRICT += r'|chỉ tuyển|chỉ dành cho|phải cư trú|không nhận ứng viên nước ngoài|केवल|निवास अनिवार्य|lazima ukae|pekee|endast|måste vara bosatt|лише|тільки|обов\x27язкове проживання'
NONREMOTE += r'|làm việc tại văn phòng|không làm việc từ xa|कार्यालय में|kazi ofisini|på kontoret|офісна робота'
NEGATIVE += r'|không nhận sinh viên mới tốt nghiệp|không dành cho người mới|नए स्नातक पात्र नहीं|endast erfarna|не для початківців'
UNPAID += r'|không lương|बिना वेतन|bila malipo|obetald|неоплачуван[а-яіїє]*'

# Role-specific entry signals, still subordinate to negative/seniority/experience checks.
BEGIN['entry056g']=r'\b(?:we (?:provide|offer) (?:full |complete )?training (?:for|to) (?:new graduates|beginners|first[- ]time applicants)|this (?:job|role|position) is suitable for (?:new entrants|career starters|first[- ]time job seekers)|(?:prior|previous) (?:work|professional) experience (?:is )?optional|no experience in (?:this|the) (?:field|industry) (?:is )?required)\b'
WORLD['global056g']=r'\b(?:applications? from (?:every country|all over the world) (?:are )?(?:welcome|accepted)|(?:we hire|we recruit) (?:from|in) any country|eligible applicants? may be based anywhere in the world)\b'
REMOTE['remote056g']=r'\b(?:this (?:role|job|position) is (?:a )?work[- ]from[- ]home (?:role|job|position)|this (?:role|job|position) is (?:entirely|fully) home[- ]based)\b'

# M04 additional explicit beginner/remote language. Existing negative, senior,
# mandatory experience and geography restrictions remain authoritative.
BEGIN['entry_m04']=r'\b(?:applicants? with no employment history (?:are )?(?:welcome|eligible)|no paid work experience (?:is )?(?:required|necessary)|this (?:role|position) is designed for (?:recent graduates|first[- ]time job seekers)|we consider candidates without professional experience|coursework (?:is )?accepted in lieu of work experience)\b'
REMOTE['remote_m04']=r'\b(?:this (?:role|position|job) is remote with no office requirement|all duties (?:are|will be) carried out remotely|work (?:is |will be )?performed entirely online)\b'
WORLD['world_m04']=r'\b(?:applicants? residing in any country (?:are )?(?:eligible|welcome)|we accept applications regardless of country of residence|candidates? from every country (?:are )?(?:eligible|welcome))\b'

# Clause-level experience requirements in years/months. Ignore company age and unrelated numbers.
N = r'(?:\d{1,2}(?:[.,]\d)?|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|un|une|deux|trois|quatre|eins|ein|zwei|drei|vier|uno|dos|tres|cuatro|um|dois|três|quatro|[一二三四五六七八九十])'
NUMS = {w:i for i,words in enumerate(('zero','one un une eins ein uno um 一','two deux zwei dos dois 二','three trois drei tres três 三','four quatre vier cuatro quatro 四','five 五','six 六','seven 七','eight 八','nine 九','ten 十','eleven','twelve')) for w in words.split()}
UNITS = r'years?|yrs?|months?|mos?|ans?|années?|jahre?n?|monate?n?|años?|meses?|anos?|mesi|jaar|maanden|lat|miesięcy|yıl|ay|лет|года|месяцев|年|个月|か月|ヶ月|년|개월|سنوات|سنة|أشهر|tahun|bulan|năm|tháng|साल|वर्ष|महीने|महीना|miaka|miezi|år|månader|років|роки|місяців|місяці'
DURATION = re.compile(rf'(?<!\w)(?P<a>{N})\s*(?P<plus>\+|or more|and above|以上|이상)?\s*(?:[-~至到]|to|à|bis|a)\s*(?P<b>{N})\s*(?P<unit>{UNITS})(?![a-z])|(?<!\w)(?P<c>{N})\s*(?P<more>\+|or more|and above|以上|이상)?\s*(?P<single>{UNITS})(?![a-z])',re.I)
CONTEXT = r'\b(?:experience|experienced|work history|professional background|similar role|similar position|relevant role|professional practice|qualification[s]?|requirements?|expérience|berufserfahrung|erfahrung|experiencia|experiência|esperienza|werkervaring|doświadczenia|deneyim|опыт|pengalaman|kinh nghiệm|uzoefu|erfarenhet|досвід)\b|अनुभव|经验|经历|経験|경력|خبرة'
OPTIONAL = r'\b(?:preferred|desirable|nice to have|a plus|an advantage|optional|not required|not necessary|not essential|bonus|souhaité[e]?|un atout|wünschenswert|von vorteil|deseable|preferible|diferencial|preferencial|preferibile|préférable|préféré|mile widziane)\b|优先|歓迎|우대|يفضل'
REQUIRED = r'\b(?:must|required|minimum|at least|mandatory|essential|need(?:ed)?|necessary|obligatoire|exigé[e]?|mindestens|erforderlich|requisit[oa]|mínimo|obrigatório|necessário|bắt buộc|tối thiểu|krävs|minst|обов\x27язково|щонайменше)\b|अनिवार्य|必须|至少|必須|필수|최소|يشترط'
NEGATED = r'\b(?:not|no|never|without|non|pas|kein|nicht|nunca)\b'


def clauses(text):
    return [x.strip() for x in re.split(r'[\n;!?]+|(?<!\d)\.(?!\d)|\s+[•▪]\s*',normal(text)) if x.strip()]

def positive_matches(patterns, text):
    for k, pattern in patterns.items():
        for m in re.finditer(pattern,text,re.I):
            # "not an entry-level role" / "not fully remote" is not affirmative.
            left=text[max(0,m.start()-28):m.start()]
            if re.search(r'(?:\bnot\b|\bno\b|\bnever\b|\bkein\w*\b|\bnicht\b|\bpas\b)\s*(?:\w+\s+){0,3}$',left):continue
            yield k

def number(s):
    if s in NUMS:return NUMS[s]
    try:return float(s.replace(',','.'))
    except ValueError:return 999


def experience(text):
    low=False;high=False;optional=[];signals=[];context_header=False;optional_header=False
    for cl in clauses(text):
        if re.match(r'^(?:preferred|nice to have|desirable|optional)(?: qualifications| skills| experience)?\s*:',cl):optional_header=True
        if re.match(r'^(?:required|minimum|essential|mandatory|requirements)(?: qualifications| skills| experience)?\s*:',cl):optional_header=False;context_header=True
        if re.match(r'^(?:benefits|about us|company|responsibilities)\s*:',cl):optional_header=context_header=False
        for m in DURATION.finditer(cl):
            # Do not conflate founding age, contract duration or salary figures with experience.
            local=cl[max(0,m.start()-70):m.end()+75]
            if not (re.search(CONTEXT,local,re.I) or context_header):continue
            if re.search(r'\b(?:company|founded|established|contract duration|contract length)\b',local) and not re.search(r'\b(?:you|candidate|applicant|must|required|minimum)\b',local):continue
            a=number(m['a'] or m['c']);b=number(m['b']) if m['b'] else a
            u=(m['unit'] or m['single']).casefold();months=not bool(re.fullmatch(r'years?|yrs?|ans?|années?|jahre?n?|años?|anos?|jaar|lat|yıl|лет|года|年|년|سنوات|سنة|tahun|năm|साल|वर्ष|miaka|år|років|роки',u))
            maximum=max(a,b)*(1 if months else 12)
            # "2+ years" sets a minimum, not an upper bound; 2 is still eligible.
            # An explicit 2–4 range remains over the approved maximum.
            tail=cl[m.end():m.end()+95];head=cl[max(0,m.start()-70):m.start()]
            opt=bool(re.search(OPTIONAL,tail,re.I) or re.search(OPTIONAL,head,re.I) or optional_header)
            req=bool(re.search(REQUIRED,head,re.I) or re.search(REQUIRED,tail,re.I))
            # "not required" is optional; do not neutralize a separate mandatory clause.
            if re.search(r'\b(?:not required|not necessary|not essential)\b',tail) and not re.search(REQUIRED,head):req=False
            if maximum>24:
                if opt and not req:
                    optional.append(cl);signals.append('higher_experience_optional')
                else:high=True;signals.append('experience_over_24_months')
            elif not opt or req:
                low=True;signals.append('experience_within_24_months')
    return {'low':low,'high':high,'optional_clauses':optional,'signals':sorted(set(signals))}


def assess(row,desc):
    title=normal(row.get('title'));text=normal(desc);loc=normal(row.get('location'));work=normal(row.get('workplace_type'))
    experience_text=re.sub(r'\b(miaka|miezi)\s+(\d{1,2})(?!\d)',r'\2 \1',text)
    ex=experience(experience_text)
    structured=row.get('_structured_experience_months')
    if type(structured) is int and structured>=0:
        if structured>24:ex['high']=True;ex['signals'].append('structured_experience_over_24')
        else:ex['low']=True;ex['signals'].append('structured_experience_within_24')
    positive=list(positive_matches(BEGIN,title+'\n'+text))
    # Two independent affirmative signals, not just a training benefit.
    if not re.search(r'\b(?:no training|training (?:is |will )?not (?:be )?provided)\b',text) and re.search(r'\b(?:full training (?:will be |is )?provided|training (?:will be |is )?provided|structured on[- ]the[- ]job training|learn on the job)\b',text) and re.search(r'\b(?:basic (?:knowledge|understanding|familiarity)|work under (?:direct )?supervision|no formal qualifications required|career changers welcome)\b',text):
        positive.append('supervised_beginner_pathway')
    if row.get('_structured_beginner_r82') is True:positive.append('structured_internship_r82')
    negative=bool(re.search(NEGATIVE,title+'\n'+text,re.I))
    from .beginner_rules_r82 import requirements_without_experience
    skills_only=not positive and not ex['low'] and not ex['high'] and requirements_without_experience(text)
    # Titles explicitly indicating senior rank are never rescued by an intern elsewhere in the description.
    senior=bool(re.search(ADVANCED,title,re.I)) and not bool(re.match(r'^(?:(?:personal|executive|administrative) )?assistant to (?:the )?',title))
    remote=list(positive_matches(REMOTE,text+'\n'+loc))
    explicit_nonremote=bool(re.search(NONREMOTE,loc+'\n'+text,re.I) or work in ('onsite','on-site','on site','hybrid','in-office'))
    from .backlog_rules_r81 import restriction_text
    restricted=bool(re.search(RESTRICT,loc+'\n'+restriction_text(text),re.I) or re.search(r'\b(?:germany|france|spain|china|india|japan|canada|australia|europe|philippines|united states|uk|usa|eu|apac|latam) (?:only|exclusively)\b',loc+'\n'+text,re.I))
    global_evidence=list(positive_matches(WORLD,text))
    # A foreign-only structured location conflicts with an asserted worldwide phrase.
    if global_evidence and re.search(r'\b(?:remote|remotely)\s*[-,:]\s*(?:europe|germany|france|spain|china|india|japan|canada|australia|united states|usa|uk|philippines|apac|latam)\b',loc) and not re.search(r'\b(?:worldwide|global|nigeria|africa)\b',loc):restricted=True
    unpaid=bool(re.search(UNPAID,title+'\n'+text,re.I))
    # English disclosure statements are not explicit nonpayment; existing pay parser handles them.
    foreign_unpaid=bool(re.search(r'non rémunéré|sans rémunération|unbezahlt|sin remuneración|no remunerad[oa]|não remunerad[oa]|sem remuneração|non retribuito|onbetaald|bez wynagrodzenia|ücretsiz staj|неоплачиваем|tanpa bayaran|không lương|बिना वेतन|bila malipo|obetald|неоплачуван[а-яіїє]*|无薪|无偿|無給|무급|بدون أجر|غير مدفوع',title+'\n'+text,re.I))
    return {'version':VERSION,'beginner': 'excluded' if senior or negative or ex['high'] else 'supported' if positive or ex['low'] else 'experience_not_stated' if skills_only else 'unresolved',
            'beginner_signals':sorted(set(positive+ex['signals']+(['skills_only_requirements_r82'] if skills_only else []))), 'senior':senior,'negative_beginner':negative,'experience_high':ex['high'],
            'optional_clauses':ex['optional_clauses'],'remote_signal':bool(remote),'remote_languages':sorted(set(remote)),
            'nonremote_conflict':explicit_nonremote,'restricted':restricted,'global_signal':bool(global_evidence),'global_languages':sorted(set(global_evidence)),
            'foreign_unpaid':foreign_unpaid,'unpaid_signal':unpaid}


def derived(a):
    return {k:v for k,v in a.items() if k!='optional_clauses'}


def evaluation_description(desc, evidence):
    """Mask only durations explicitly described as optional. All other words stay available
    to legacy geography, fee, closure and qualification gates. Never erase mandatory text."""
    text=normal(desc)
    for clause in evidence['optional_clauses']:
        if clause in text and not evidence['experience_high']:
            text=text.replace(clause,DURATION.sub('optional experience preference',clause),1)
    return text

# M42A: bounded factual labels for the existing assessment047 JSON. No raw
# licensed description, guesses about availability, or model-produced facts.
def student_work_facts(row, desc):
    text = normal(desc)[:30000]
    title = normal(row.get('title'))[:240]
    def kinds(patterns, value):
        return [key for key, pattern in patterns.items() if re.search(pattern, value)]
    role = kinds({'internship':r'\b(?:internship|intern|siwes|industrial attachment)\b',
                  'freelance':r'\b(?:freelance|freelancer|gig)\b',
                  'part_time':r'\bpart[- ]time\b','full_time':r'\bfull[- ]time\b',
                  'entry_level':r'\b(?:entry[- ]level|junior|graduate trainee)\b',
                  'short_contract':r'\b(?:short[- ]term contract|short[- ]term assignment)\b'}, title)
    # Accept explicit employment-type labels, not general benefits or related roles.
    for cl in clauses(text):
        if re.match(r'^(?:employment type|job type|contract type|position type)\s*:',cl) and not re.search(r'\b(?:not|no|may|might)\b',cl):
            role += kinds({'internship':r'\binternship\b','freelance':r'\bfreelance\b','part_time':r'\bpart[- ]time\b','full_time':r'\bfull[- ]time\b','short_contract':r'\bshort[- ]term\b'},cl)
    role=sorted(set(role))
    if re.search(r'\b(?:not (?:an? )?|no )(?:part[- ]time|full[- ]time|internship|freelance|entry[- ]level)\b',title):role=[]
    hours=set(); flex=set(); qualifications=set(); flags=set()
    for cl in clauses(text):
        if re.search(r'\b(?:may|might|up to|depending|approximately|example|previous|optional|not guaranteed)\b',cl):continue
        for m in re.finditer(r'\b(\d{1,2})(?:\s*(?:-|to)\s*(\d{1,2}))?\s*hours?\s*(?:per|a|each|/)\s*week\b',cl):
            a,b=int(m[1]),int(m[2] or m[1])
            if 0<a<=b<=84 and not re.search(r'\b(?:not|no|training|availability of support)\b',cl):hours.add((a,b))
        if re.search(r'\b(?:flexible (?:working hours|schedule|work hours)|choose your own (?:hours|schedule)|set your own hours)\b',cl) and not re.search(r'\b(?:not|no|without)\b',cl):flex.add('flexible')
        if re.search(r'\b(?:fixed (?:working hours|schedule|shift)|no flexible (?:hours|schedule)|not flexible)\b',cl):flex.add('fixed')
        if re.search(r'\b(?:required|must|minimum|essential)\b',cl) and not re.search(r'\b(?:not required|not necessary|preferred|optional|or equivalent)\b',cl):
            qualifications.update(kinds({'degree':r"\b(?:bachelor.s degree|university degree|bsc|beng)\b",'enrolled_student':r'\b(?:currently enrolled|enrolled student)\b','secondary_certificate':r'\b(?:secondary school certificate|ssce|waec)\b','professional_certification':r'\bprofessional certification\b'},cl))
    if 'full_time' in role and 'part_time' in role:flags.add('role_type_conflict')
    if len(hours)>1:flags.add('weekly_hours_conflict')
    if len(flex)>1:flags.add('flexibility_conflict')
    return {'role_types':role,'weekly_hours':list(next(iter(hours))) if len(hours)==1 else None,
            'hours_status':'conflict' if len(hours)>1 else 'supported' if hours else 'unknown',
            'flexibility':next(iter(flex)) if len(flex)==1 else 'conflict' if flex else 'unknown',
            'qualification_signals':sorted(qualifications),'conflicts':sorted(flags)}
