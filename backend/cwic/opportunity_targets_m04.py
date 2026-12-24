"""Reviewed official discovery entry points, not permission declarations or live listings."""
from urllib.parse import urlsplit

# Official entry points checked 2026-12-06. Do not assume a programme is open.
# No private application accounts, submission or scraping behind login.
TARGETS = (
 ('UN','United Nations fellowships','https://www.un.org/en/get-involved','youth fellowship open call Nigeria Africa'),
 ('UN','UN Youth Office','https://www.un.org/youthaffairs/en/un-youth-compass','youth leadership open call fellowship Africa Nigeria'),
 ('UN','UNDP fellowships','https://www.undp.org/careers/people-programmes','fellowship graduate programme Nigeria Africa application'),
 ('UN','UNDP Nigeria','https://www.undp.org/nigeria/young-africa-innovates-programme','Nigeria youth innovation grant training call for applications'),
 ('UN','UNDP YouthConnekt','https://www.undp.org/africa/youthconnekt/youth-programme','African youth skills fellowship entrepreneurship open call'),
 ('NITDA','NITDA capacity building','https://nitda.gov.ng/capacity-building/','digital skills training student certification applications'),
 ('NITDA','NITDA 3MTT','https://3mtt.nitda.gov.ng/','3MTT training new cohort applications Nigeria'),
 ('NITDA','3MTT DeepTech','https://3mtt.nitda.gov.ng/deeptech/','DeepTech upskilling programme application Nigeria'),
 ('NITDA','Office for Nigerian Digital Innovation','https://ondi.nitda.gov.ng/','innovation challenge accelerator training application Nigeria'),
 ('PTDF','PTDF scholarship guidelines','https://scholarship.ptdf.gov.ng/guidelines','in country overseas scholarship call application Nigeria'),
 ('PTDF','PTDF research grant','https://oilandgasresearch.ptdf.gov.ng/','research grant call for proposals Nigeria'),
 ('State boards','Lagos State Scholarship Board','https://scholarshipboard.lagosstate.gov.ng/','Lagos scholarship bursary application'),
 ('State boards','Kwara State Scholarship Board','https://scholarship.kwarastate.gov.ng/portal/','Kwara scholarship bursary application'),
 ('State boards','Kaduna official services','https://kdsg.gov.ng/e-services/','Kaduna scholarship bursary application'),
 ('State boards','Federal scholarship department','https://education.gov.ng/scholarship-award-department/','Nigeria state scholarship board bursary application'),
 ('TEF','Tony Elumelu Foundation','https://www.tonyelumelufoundation.org/tef-entrepreneurship-programme','entrepreneurship seed capital applications Africa Nigeria'),
 ('TEF','TEF UNDP programme','https://www.tonyelumelufoundation.org/tef-undp-entrepreneurship-programme','youth entrepreneurship funding open call Africa Nigeria'),
 ('EURAXESS','EURAXESS funding','https://euraxess.ec.europa.eu/jobs/search','research grant studentship PhD international Nigeria'),
 ('EURAXESS','EURAXESS funding overview','https://euraxess.ec.europa.eu/jobs','funded research mobility studentship international Africa'),
 ('EU','EU Funding & Tenders','https://ec.europa.eu/info/funding-tenders/opportunities/portal/','Africa Nigeria research mobility education student eligible open call'),
 ('EU','European Research Council','https://erc.europa.eu/apply-grant','research grants application Africa international'),
 ('University','Oxford graduate funding','https://www.ox.ac.uk/students/fees-funding/search/graduate','scholarship studentship Nigeria international funding'),
 ('University','Oxford undergraduate funding','https://www.ox.ac.uk/admissions/undergraduate/fees-and-funding/fees-funding-and-scholarships','international undergraduate scholarship Nigeria'),
 ('University','Cambridge postgraduate funding','https://www.postgraduate.study.cam.ac.uk/funding','international studentship scholarship Nigeria Africa'),
 ('University','Cambridge funding search','https://www.student-funding.cam.ac.uk/?page=1','funded postgraduate scholarship studentship international Nigeria'),
)
# R80 researched public entry points (discovery leads only, never grants or open calls).
EXPANSION_R80 = (
 ('International funding','DAAD scholarships','https://www.daad.de/en/studying-in-germany/scholarships/','DAAD Nigeria international scholarships application'),
 ('International funding','DAAD scholarship database','https://www2.daad.de/deutschland/stipendium/datenbank/en/21148-scholarship-database/','DAAD postgraduate scholarship Nigeria application'),
 ('Corporate Nigeria','MTN Foundation scholarships','https://www.mtn.ng/foundation/mtn-scholarships/','Nigeria undergraduate MTN scholarship application'),
 ('Corporate Nigeria','TotalEnergies scholarships','https://csr-ngscholarship.totalenergies.com/scholarships/','NNPC TotalEnergies undergraduate scholarship application Nigeria'),
 ('Corporate Nigeria','TotalEnergies merit scheme','https://csr-ngscholarship.totalenergies.com/scholarships/nmss','national merit scholarship Nigeria students application'),
 ('Corporate Nigeria','Seplat scholarships','https://www.seplatenergy.com/news-media/news/nnpcseplat-jv-national-undergraduate-scholarship-2026/','Seplat scholarship next application Nigeria undergraduates'),
 ('African foundations','Mastercard Foundation Scholars','https://mastercardfdn.org/en/what-we-do/our-programs/mastercard-foundation-scholars-program/','Mastercard Foundation partner university scholarship African students applications'),
 ('African foundations','Mastercard Foundation partner institutions','https://mastercardfdn.org/en/what-we-do/our-programs/mastercard-foundation-scholars-program/where-to-apply','Mastercard Foundation partner universities scholarships Nigeria'),
 ('Multilateral','World Bank scholarships','https://www.worldbank.org/en/programs/scholarships','World Bank scholarship Nigeria eligible application'),
 ('Multilateral','World Bank graduate scholarship','https://www.worldbank.org/en/programs/scholarships/jj-wbgsp','World Bank graduate scholarship participating universities application'),
 ('Multilateral','AfDB internship programme','https://www.afdb.org/en/about-us/careers/internship-programme/overview','African Development Bank internship application Nigeria'),
 ('Multilateral','AfDB internship eligibility','https://www.afdb.org/en/about-us/careers/internship-programme/eligibility-requirements','African Development Bank student internship application'),
 ('Multilateral','AfDB young professionals','https://www.afdb.org/en/about-us/careers/young-professionals-program-ypp','AfDB young professionals programme Nigeria application'),
 ('EU education','Erasmus Mundus Joint Masters','https://erasmus-plus.ec.europa.eu/opportunities/individuals/students/erasmus-mundus-joint-masters','Erasmus Mundus funded joint masters Nigeria applicants'),
 ('EU education','European Education Area funding','https://education.ec.europa.eu/study-in-europe/planning-your-studies/scholarships-and-funding','European scholarships grants Nigeria international students'),
 ('EU education','European joint programmes by theme','https://education.ec.europa.eu/study-in-europe/programmes-and-fields/programmes-by-theme','Erasmus Mundus joint masters scholarship university applications'),
 ('EU education','European joint AI programmes','https://education.ec.europa.eu/study-in-europe/programmes-and-fields/programmes-by-theme/artificial-intelligence','Erasmus Mundus artificial intelligence scholarships application'),
 ('International funding','Commonwealth Foundation grants','https://commonwealthfoundation.com/grants/annual/','Commonwealth Foundation Nigeria youth organisation grants eligibility'),
 ('International funding','Commonwealth scholarships','https://cscuk.fcdo.gov.uk/scholarships/','Commonwealth scholarship Nigeria masters PhD application'),
 ('International funding','Commonwealth scholarship filter','https://cscuk.fcdo.gov.uk/scholarships-filter-search','Commonwealth scholarship Nigeria eligibility application'),
 ('International funding','Chevening Nigeria','https://www.chevening.org/scholarship/nigeria/','Chevening Nigeria scholarship application timeline'),
 ('International funding','GREAT scholarships Nigeria','https://study-uk.britishcouncil.org/scholarships-funding/great-scholarships/nigeria','Nigeria GREAT scholarships UK university application'),
 ('International funding','MEXT scholarship','https://www.studyinjapan.go.jp/en/planning/scholarships/mext-scholarships/','MEXT Nigeria undergraduate graduate scholarship application'),
 ('International funding','JASSO scholarships','https://www.studyinjapan.go.jp/en/planning/scholarships/jasso-scholarships/','JASSO international student scholarship Nigeria applications'),
 ('International funding','Global Korea Scholarship','https://studyinkorea.go.kr/en/plan/scholarship.do','Global Korea Scholarship Nigeria undergraduate graduate application'),
 ('University','ETH Zurich excellence scholarships','https://ethz.ch/students/en/studies/financial/scholarships/excellencescholarship.html','ETH Zurich excellence scholarship Nigeria applicants'),
)
# Preserve the original TARGETS interface for all seed and dashboard consumers.
TARGETS = TARGETS + EXPANSION_R80

STATES = ('Abia','Adamawa','Akwa Ibom','Anambra','Bauchi','Bayelsa','Benue','Borno','Cross River','Delta','Ebonyi','Edo','Ekiti','Enugu','Gombe','Imo','Jigawa','Kaduna','Kano','Katsina','Kebbi','Kogi','Kwara','Lagos','Nasarawa','Niger','Ogun','Ondo','Osun','Oyo','Plateau','Rivers','Sokoto','Taraba','Yobe','Zamfara','Federal Capital Territory Abuja')

# Interleave state searches and publisher searches; no invented state URLs.
# Registry targets plus 37 geographically targeted searches (legacy cursor).
def targeted(index):
    if type(index) is not int or index < 0: raise ValueError('Invalid target cursor')
    slot = index % (len(TARGETS)+len(STATES))
    if slot < len(TARGETS):
        _,_,url,query=TARGETS[slot]
        return query,urlsplit(url).hostname
    return f'{STATES[slot-len(TARGETS)]} Nigeria state government scholarship board bursary tertiary student application official',None

def families():
    return sorted({t[0] for t in TARGETS})


def targeted_r80(index):
    if type(index) is not int or index<0:raise ValueError('Invalid target cursor')
    if index%2==0:
        _,_,url,query=TARGETS[(index//2)%len(TARGETS)]
        return query,urlsplit(url).hostname
    return f'{STATES[(index//2)%len(STATES)]} Nigeria state government scholarship board bursary tertiary student application official',None
