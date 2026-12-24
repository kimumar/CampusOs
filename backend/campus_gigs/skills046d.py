"""Derived skill concepts from approved vacancy evidence, not republished text.
Conservative context and ontology-based semantics; no learned language model.
"""
import re

# Each canonical concept has synonymous task descriptions, and explicit tool names.
CONCEPTS = {
 'Python':['python','python scripting'], 'JavaScript':['javascript','js','ecmascript'], 'TypeScript':['typescript'], 'SQL':['sql','structured query language','database queries','query relational databases','querying relational databases'],
 'Excel':['excel','microsoft excel','pivot tables','pivot table','vlookup','xlookup','spreadsheet formulas'], 'Power BI':['power bi','powerbi','dax'], 'Tableau':['tableau'],
 'Data analysis':['data analysis','data analytics','analyse datasets','analyze datasets','analysing data','analyzing data','analyse data','analyze data','interpret data','data interpretation','exploratory data analysis'],
 'Customer support':['customer support','customer service','resolve customer issues','respond to customer enquiries','respond to customer inquiries','handle customer complaints','assist customers'],
 'Technical support':['technical support','help desk','helpdesk','troubleshoot technical issues','resolve technical problems','it support'],
 'Writing':['copywriting','content writing','technical writing','write articles','draft content','produce written content','writing reports'],
 'Research':['research','literature review','conduct research','gather evidence','desk research'], 'Project management':['project management','coordinate projects','manage project timelines','project planning'],
 'Accounting':['accounting','bookkeeping','reconcile accounts','financial reconciliation','accounts payable','accounts receivable','financial statements'],
 'Digital marketing':['digital marketing','social media marketing','online marketing','digital campaigns'], 'SEO':['seo','search engine optimization','search engine optimisation','keyword research','on page optimization'],
 'Graphic design':['graphic design','figma','canva','visual design','create graphics'], 'Software testing':['software testing','quality assurance','qa testing','test cases','bug reports','test software','manual testing','regression testing'],
 'Git':['git','github','version control'], 'Django':['django'], 'Flutter':['flutter','dart'], 'React':['react','react.js'], 'HTML':['html'], 'CSS':['css'], 'Linux':['linux'],
 'AutoCAD':['autocad','auto cad'], 'SolidWorks':['solidworks','solid works'], 'MATLAB':['matlab'], 'Communication':['communication skills','written communication','verbal communication','communicate clearly'],
 'Data annotation':['data annotation','data labeling','data labelling','label data','annotate data','label datasets','annotate datasets'], 'Translation':['translation','translate documents'],
 'Teaching':['teaching','tutoring','teach students','deliver lessons'], 'Microsoft Office':['microsoft office','ms office','office 365'], 'Google Analytics':['google analytics','ga4'], 'Meta Ads':['meta ads','facebook ads','facebook advertising'],
 'Data visualization':['data visualization','data visualisation','visualize data','visualise data','create dashboards','build dashboards','dashboard reporting'],
 'CAD':['computer aided design','computer-aided design','cad modelling','cad modeling','3d modelling','3d modeling'],
 'Statistics':['statistics','statistical analysis','hypothesis testing','regression analysis'], 'Data cleaning':['data cleaning','clean data','clean datasets','data cleansing','prepare datasets'],
 'Spreadsheet skills':['spreadsheets','spreadsheet','google sheets'], 'CRM':['crm','customer relationship management','salesforce','hubspot'],
 'Email marketing':['email marketing','email campaigns','klaviyo','mailchimp'], 'Paid media':['paid media','paid advertising','media buying','ppc','pay per click','pay-per-click'],
 'Automation':['process automation','automate workflows','workflow automation'], 'API integration':['api integration','rest api','restful api','integrate apis'],
 'Data entry':['data entry','enter data','update records'], 'Administration':['administrative support','administrative tasks','calendar management','schedule meetings'],
 'Cybersecurity':['cybersecurity','information security','security monitoring'], 'Machine learning':['machine learning','ml models','train models'],
 'Video editing':['video editing','edit videos','premiere pro','davinci resolve'], 'UX research':['ux research','user research','usability testing'],
 'Financial analysis':['financial analysis','financial modelling','financial modeling','financial forecasting'], 'Operations':['operations management','process improvement','operational support'],
 'Supply chain':['supply chain','inventory management','logistics coordination'], 'Engineering analysis':['engineering analysis','engineering calculations','simulation analysis'],
 'Lab skills':['laboratory techniques','laboratory testing','lab testing','experimental design'], 'Fundraising':['fundraising','grant writing','donor relations'],
 'Community management':['community management','moderate communities','community engagement'], 'AI evaluation':['evaluate ai responses','evaluate model outputs','ai evaluation','llm evaluation','rate ai responses'],
 'Accessibility':['accessibility testing','web accessibility','wcag'], 'Cloud computing':['cloud computing','aws','azure','google cloud'],
}
# Only these directional, explainable adjacent skills are suggested as transferable, never exact matches.
RELATED={
 'SQL':['Data analysis','Data cleaning'], 'Data analysis':['Statistics','Data visualization','SQL','Data cleaning','Excel','Power BI','Tableau'],
 'Excel':['Spreadsheet skills','Microsoft Office','Google Analytics'], 'Spreadsheet skills':['Excel','Microsoft Office'], 'Power BI':['Data visualization','Tableau','Data analysis','Excel'], 'Tableau':['Data visualization','Power BI','Data analysis'],
 'Data visualization':['Power BI','Tableau','Excel'], 'Data cleaning':['SQL','Excel','Python','Data analysis'], 'Statistics':['Data analysis','Research'],
 'Technical support':['Customer support','Software testing','Linux'], 'Customer support':['Technical support','CRM','Communication'], 'CRM':['Customer support','Digital marketing'],
 'Python':['Django','Automation','API integration'], 'Django':['Python','API integration'], 'JavaScript':['TypeScript','React'], 'TypeScript':['JavaScript','React'], 'React':['JavaScript','TypeScript','HTML','CSS'],
 'API integration':['Django','Python','JavaScript'], 'Software testing':['Accessibility','Git','Technical support'], 'CAD':['AutoCAD','SolidWorks'], 'AutoCAD':['CAD','SolidWorks'], 'SolidWorks':['CAD','AutoCAD'],
 'Paid media':['Meta Ads','Digital marketing','Google Analytics'], 'Meta Ads':['Paid media','Digital marketing'], 'Digital marketing':['SEO','Email marketing','Paid media','Meta Ads'], 'SEO':['Digital marketing','Writing'],
 'Email marketing':['Digital marketing','Writing','CRM'], 'Writing':['Communication','Research'], 'Research':['UX research','Statistics','Lab skills'], 'AI evaluation':['Data annotation','Research','Software testing'], 'Data annotation':['AI evaluation','Data entry'],
 'Accounting':['Financial analysis','Excel'], 'Financial analysis':['Accounting','Excel','Statistics'], 'Project management':['Administration','Operations'], 'Operations':['Project management','Administration','Supply chain'],
}
REQUIRED=re.compile(r'\b(?:must|mandatory|required|requirements?|essential|minimum|proficiency in|experience with|knowledge of|need to)\b',re.I)
PREFERRED=re.compile(r'\b(?:preferred|desirable|optional|nice to have|nice-to-have|bonus|advantage|a plus|beneficial)\b',re.I)
NEGATED=re.compile(r'\b(?:no (?:prior )?(?:experience|knowledge|proficiency) (?:in|with|of)|no need (?:for|to know)|not required|not necessary|not needed|without (?:prior )?(?:experience|knowledge)|do not need)\b',re.I)
PATTERNS={skill:re.compile(r'(?<![\w])(?:'+ '|'.join(re.escape(a) for a in sorted(aliases,key=len,reverse=True))+r')(?![\w])',re.I) for skill,aliases in CONCEPTS.items()}


def extract_skills(text):
    """Extract factual concepts only; no raw job text, salaries or applicant information stored."""
    found={}; heading='mentioned'; weights={'mentioned':0,'preferred':1,'required':2}
    for part in re.split(r'[\n\r;•]+|(?<=[.!?])\s+',str(text or '')[:16000]):
        part=part.strip()
        if not part:continue
        if re.fullmatch(r'(?:required qualifications|required skills|requirements|must have|essential skills|minimum qualifications)\s*:',part,re.I):heading='required';continue
        if re.fullmatch(r'(?:preferred qualifications|nice to have|desirable skills|bonus skills|preferred skills)\s*:',part,re.I):heading='preferred';continue
        if re.fullmatch(r'(?:responsibilities|about us|benefits|what we offer|duties)\s*:',part,re.I):heading='mentioned';continue
        # A negated or mixed sentence is deliberately not asserted as a requirement.
        if NEGATED.search(part):continue
        mode='preferred' if PREFERRED.search(part) else 'required' if REQUIRED.search(part) else heading
        for name,pattern in PATTERNS.items():
            if pattern.search(part):
                if name not in found or weights[mode]>weights[found[name]]:found[name]=mode
    return [{'skill':skill,'level':level} for skill,level in sorted(found.items(),key=lambda item:(-weights[item[1]],item[0]))][:40]
