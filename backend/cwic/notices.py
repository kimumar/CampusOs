"""Draft contextual notices; not a substitute for reviewed contractual policies."""
NOTICES = {
 'academics': 'Academic calculations and planning suggestions are estimates. Confirm official results, deadlines and instructions with your university.',
 'ocr': 'Extracted text may contain errors. Verify against the original document. Only upload or share content you have permission to use.',
 'gigs': 'Job discovery does not guarantee employment, eligibility or compensation. Verify the original listing. Never pay recruitment fees or disclose passwords.',
 'opportunities': 'Awards, eligibility, funding and deadlines are determined by the provider. Verify the original source before applying.',
 'connect': 'Representative authorization does not guarantee announcement accuracy or institutional endorsement. Confirm consequential instructions with the relevant university authority.',
 'circles': 'Peer contributions may be inaccurate. Respect privacy, intellectual property and academic integrity. Report or block abusive behavior.',
 'worklife': 'You are opening a separate website with its own terms and privacy practices.',
 'backup': 'Academic records are stored on your device. If you lose your device or backup password, data may be permanently unrecoverable. Keep encrypted backups safe.',
 'pulse': 'Statistics describe participating users, not necessarily the entire university population.',
 'offline': 'Previously verified local academic records remain available offline. Paid access is time limited and requires verification; offline access never grants online career or paid services.',
}

# Additional reviewed academic content slots; existing original notices remain immutable.
from accounts.remote_enforcement_rules_r36 import ACADEMIC_SWITCHES
for _feature in ACADEMIC_SWITCHES:
    NOTICES.setdefault(_feature, NOTICES['academics'])
NOTICES['cv']=NOTICES['gigs']
