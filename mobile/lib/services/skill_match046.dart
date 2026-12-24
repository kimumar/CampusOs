// Local concept and context matching. No private profile data leaves the device.
const skillTerms046 = <String, List<String>>{
  "Python": ["python", "python scripting"],
  "JavaScript": ["javascript", "js", "ecmascript"],
  "TypeScript": ["typescript"],
  "SQL": ["sql", "structured query language", "database queries", "query relational databases", "querying relational databases"],
  "Excel": ["excel", "microsoft excel", "pivot tables", "pivot table", "vlookup", "xlookup", "spreadsheet formulas"],
  "Power BI": ["power bi", "powerbi", "dax"],
  "Tableau": ["tableau"],
  "Data analysis": ["data analysis", "data analytics", "analyse datasets", "analyze datasets", "analysing data", "analyzing data", "analyse data", "analyze data", "interpret data", "data interpretation", "exploratory data analysis"],
  "Customer support": ["customer support", "customer service", "resolve customer issues", "respond to customer enquiries", "respond to customer inquiries", "handle customer complaints", "assist customers"],
  "Technical support": ["technical support", "help desk", "helpdesk", "troubleshoot technical issues", "resolve technical problems", "it support"],
  "Writing": ["copywriting", "content writing", "technical writing", "write articles", "draft content", "produce written content", "writing reports"],
  "Research": ["research", "literature review", "conduct research", "gather evidence", "desk research"],
  "Project management": ["project management", "coordinate projects", "manage project timelines", "project planning"],
  "Accounting": ["accounting", "bookkeeping", "reconcile accounts", "financial reconciliation", "accounts payable", "accounts receivable", "financial statements"],
  "Digital marketing": ["digital marketing", "social media marketing", "online marketing", "digital campaigns"],
  "SEO": ["seo", "search engine optimization", "search engine optimisation", "keyword research", "on page optimization"],
  "Graphic design": ["graphic design", "figma", "canva", "visual design", "create graphics"],
  "Software testing": ["software testing", "quality assurance", "qa testing", "test cases", "bug reports", "test software", "manual testing", "regression testing"],
  "Git": ["git", "github", "version control"],
  "Django": ["django"],
  "Flutter": ["flutter", "dart"],
  "React": ["react", "react.js"],
  "HTML": ["html"],
  "CSS": ["css"],
  "Linux": ["linux"],
  "AutoCAD": ["autocad", "auto cad"],
  "SolidWorks": ["solidworks", "solid works"],
  "MATLAB": ["matlab"],
  "Communication": ["communication skills", "written communication", "verbal communication", "communicate clearly"],
  "Data annotation": ["data annotation", "data labeling", "data labelling", "label data", "annotate data", "label datasets", "annotate datasets"],
  "Translation": ["translation", "translate documents"],
  "Teaching": ["teaching", "tutoring", "teach students", "deliver lessons"],
  "Microsoft Office": ["microsoft office", "ms office", "office 365"],
  "Google Analytics": ["google analytics", "ga4"],
  "Meta Ads": ["meta ads", "facebook ads", "facebook advertising"],
  "Data visualization": ["data visualization", "data visualisation", "visualize data", "visualise data", "create dashboards", "build dashboards", "dashboard reporting"],
  "CAD": ["computer aided design", "computer-aided design", "cad modelling", "cad modeling", "3d modelling", "3d modeling"],
  "Statistics": ["statistics", "statistical analysis", "hypothesis testing", "regression analysis"],
  "Data cleaning": ["data cleaning", "clean data", "clean datasets", "data cleansing", "prepare datasets"],
  "Spreadsheet skills": ["spreadsheets", "spreadsheet", "google sheets"],
  "CRM": ["crm", "customer relationship management", "salesforce", "hubspot"],
  "Email marketing": ["email marketing", "email campaigns", "klaviyo", "mailchimp"],
  "Paid media": ["paid media", "paid advertising", "media buying", "ppc", "pay per click", "pay-per-click"],
  "Automation": ["process automation", "automate workflows", "workflow automation"],
  "API integration": ["api integration", "rest api", "restful api", "integrate apis"],
  "Data entry": ["data entry", "enter data", "update records"],
  "Administration": ["administrative support", "administrative tasks", "calendar management", "schedule meetings"],
  "Cybersecurity": ["cybersecurity", "information security", "security monitoring"],
  "Machine learning": ["machine learning", "ml models", "train models"],
  "Video editing": ["video editing", "edit videos", "premiere pro", "davinci resolve"],
  "UX research": ["ux research", "user research", "usability testing"],
  "Financial analysis": ["financial analysis", "financial modelling", "financial modeling", "financial forecasting"],
  "Operations": ["operations management", "process improvement", "operational support"],
  "Supply chain": ["supply chain", "inventory management", "logistics coordination"],
  "Engineering analysis": ["engineering analysis", "engineering calculations", "simulation analysis"],
  "Lab skills": ["laboratory techniques", "laboratory testing", "lab testing", "experimental design"],
  "Fundraising": ["fundraising", "grant writing", "donor relations"],
  "Community management": ["community management", "moderate communities", "community engagement"],
  "AI evaluation": ["evaluate ai responses", "evaluate model outputs", "ai evaluation", "llm evaluation", "rate ai responses"],
  "Accessibility": ["accessibility testing", "web accessibility", "wcag"],
  "Cloud computing": ["cloud computing", "aws", "azure", "google cloud"],
};
const relatedSkills046d = <String, List<String>>{
  "SQL": ["Data analysis", "Data cleaning"],
  "Data analysis": ["Statistics", "Data visualization", "SQL", "Data cleaning", "Excel", "Power BI", "Tableau"],
  "Excel": ["Spreadsheet skills", "Microsoft Office", "Google Analytics"],
  "Spreadsheet skills": ["Excel", "Microsoft Office"],
  "Power BI": ["Data visualization", "Tableau", "Data analysis", "Excel"],
  "Tableau": ["Data visualization", "Power BI", "Data analysis"],
  "Data visualization": ["Power BI", "Tableau", "Excel"],
  "Data cleaning": ["SQL", "Excel", "Python", "Data analysis"],
  "Statistics": ["Data analysis", "Research"],
  "Technical support": ["Customer support", "Software testing", "Linux"],
  "Customer support": ["Technical support", "CRM", "Communication"],
  "CRM": ["Customer support", "Digital marketing"],
  "Python": ["Django", "Automation", "API integration"],
  "Django": ["Python", "API integration"],
  "JavaScript": ["TypeScript", "React"],
  "TypeScript": ["JavaScript", "React"],
  "React": ["JavaScript", "TypeScript", "HTML", "CSS"],
  "API integration": ["Django", "Python", "JavaScript"],
  "Software testing": ["Accessibility", "Git", "Technical support"],
  "CAD": ["AutoCAD", "SolidWorks"],
  "AutoCAD": ["CAD", "SolidWorks"],
  "SolidWorks": ["CAD", "AutoCAD"],
  "Paid media": ["Meta Ads", "Digital marketing", "Google Analytics"],
  "Meta Ads": ["Paid media", "Digital marketing"],
  "Digital marketing": ["SEO", "Email marketing", "Paid media", "Meta Ads"],
  "SEO": ["Digital marketing", "Writing"],
  "Email marketing": ["Digital marketing", "Writing", "CRM"],
  "Writing": ["Communication", "Research"],
  "Research": ["UX research", "Statistics", "Lab skills"],
  "AI evaluation": ["Data annotation", "Research", "Software testing"],
  "Data annotation": ["AI evaluation", "Data entry"],
  "Accounting": ["Financial analysis", "Excel"],
  "Financial analysis": ["Accounting", "Excel", "Statistics"],
  "Project management": ["Administration", "Operations"],
  "Operations": ["Project management", "Administration", "Supply chain"],
};
List<String> mentionedSkills046(String description) {
  final text = description.toLowerCase();
  return skillTerms046.entries.where((entry) => entry.value.any((alias) =>
    RegExp('(^|[^a-z0-9])${RegExp.escape(alias)}([^a-z0-9]|\$)').hasMatch(text)))
    .map((entry)=>entry.key).toList();
}
List<String> matchedSkills046(List<String> mentioned, Set<String> declared) => mentioned.where(declared.contains).toList();
List<String> gaps046(List<String> mentioned, Set<String> declared) => mentioned.where((s)=>!declared.contains(s)).toList();

class SkillEvidence046d {
  const SkillEvidence046d(this.skill, this.level);
  final String skill;
  final String level;
}
// Context cues identify requirements versus preferences; ambiguous text is only a mention.
final _required046d = RegExp(r'\b(must|required|mandatory|requirements?|essential|minimum|proficiency in|experience with|knowledge of|need to)\b',caseSensitive:false);
final _preferred046d = RegExp(r'\b(preferred|desirable|optional|nice to have|nice-to-have|bonus|advantage|a plus|beneficial)\b',caseSensitive:false);
final _negated046d = RegExp(r'\b(no (?:prior )?(?:experience|knowledge|proficiency) (?:in|with|of)|no need|not required|not necessary|not needed|without (?:prior )?(?:experience|knowledge)|do not need|do not know|don.t know|never used|haven.t used|have not used|not familiar with|learning|want to learn|need to learn)\b',caseSensitive:false);
const _levels046d = {'mentioned':0,'preferred':1,'required':2};
List<SkillEvidence046d> extractSkillEvidence046d(String text) {
  final found=<String,String>{};
  var heading='mentioned';
  for(final part in text.split(RegExp(r'[\n\r;•]+|[.!?]\s+'))) {
    final line=part.trim().toLowerCase();
    if(RegExp(r'^(required qualifications|required skills|requirements|must have|essential skills|minimum qualifications)\s*:$').hasMatch(line)){heading='required';continue;}
    if(RegExp(r'^(preferred qualifications|preferred skills|nice to have|desirable skills|bonus skills)\s*:$').hasMatch(line)){heading='preferred';continue;}
    if(RegExp(r'^(responsibilities|about us|benefits|what we offer|duties)\s*:$').hasMatch(line)){heading='mentioned';continue;}
    if(_negated046d.hasMatch(part)) continue;
    final level=_preferred046d.hasMatch(part)?'preferred':_required046d.hasMatch(part)?'required':heading;
    for(final skill in mentionedSkills046(part)) {
      if(!found.containsKey(skill)||_levels046d[level]!>_levels046d[found[skill]]!) found[skill]=level;
    }
  }
  return found.entries.map((e)=>SkillEvidence046d(e.key,e.value)).toList();
}
List<SkillEvidence046d> vacancySkills046d(Object? raw, String localText) {
  final merged=<String,String>{};
  void add(String skill,String level){
    if(!skillTerms046.containsKey(skill)||!_levels046d.containsKey(level)) return;
    if(!merged.containsKey(skill)||_levels046d[level]!>_levels046d[merged[skill]]!) merged[skill]=level;
  }
  if(raw is List) {
    for(final item in raw.take(40)) {
      if(item is Map && item['skill'] is String && item['level'] is String) add(item['skill'] as String,item['level'] as String);
    }
  }
  for(final item in extractSkillEvidence046d(localText)) {add(item.skill,item.level);}
  final result=merged.entries.map((e)=>SkillEvidence046d(e.key,e.value)).toList();
  result.sort((a,b){final n=_levels046d[b.level]!.compareTo(_levels046d[a.level]!);return n==0?a.skill.compareTo(b.skill):n;});
  return result;
}
List<String> profileSuggestions046d(String text) => extractSkillEvidence046d(text).map((e)=>e.skill).toList();
List<String> transferable046d(String skill,Set<String> declared) => (relatedSkills046d[skill]??const <String>[]).where(declared.contains).toList();
