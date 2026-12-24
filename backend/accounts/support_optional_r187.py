"""Explicit support-only lookup; one existing optional residual compute lane.

Only a fixed public Campus Walk help reference reaches the model. The current
student question is selected from a fixed list, not the private ticket text.
The answer must match an entire vetted reference sentence. No new quotas or
financial/account mutations, and never a condition for human assistance.
"""
from .support_rules_r180 import message

FAQ={
 'planning':'Open Academic Planning to review your study blocks and select a feasible routine. Confirm a proposed plan before saving it. Recorded study blocks do not change official task completion.',
 'notes':'Open Smart Notes to create or review your own local notes. Choose the study action to work with a saved note. Export important records before deleting them.',
 'timetable':'Open Timetable and review the selected course or manual course label. Select the day and a nonoverlapping start and end time. Review your entry before saving.',
 'report':'Open the Weekly Academic Report to review your recorded learning activity. Study time and self-ratings are not official grades. Review missing records in the relevant academic feature.',
 'circles':'Open collaborative study and review the session invitation, schedule and membership before joining. Current account allowances and availability apply. Request human help if the session remains unavailable.',
}
QUESTIONS={key:'Where can I find help with '+key+' in Campus Walk?' for key in FAQ}
FALLBACK='Automated support: Optional help is unavailable. Your support case is retained; request human assistance at any time.'


def reference(key):
    if type(key) is not str or key not in FAQ:raise ValueError('Choose a listed Campus Walk feature')
    return FAQ[key],QUESTIONS[key]


def checked_answer(key,draft):
    excerpt,_=reference(key)
    answer=draft.get('answer') if isinstance(draft,dict) else None
    # The grounded generator returns full safe contiguous source sentences;
    # reject even an independently computed answer in this support-only lane.
    sentences=excerpt.split('. ')
    allowed=set()
    for i in range(len(sentences)):
        for j in range(i+1,len(sentences)+1):
            text='. '.join(sentences[i:j]);allowed.add(text if text.endswith('.') else text+'.')
    if answer not in allowed:raise ValueError('Optional support answer not in approved help reference')
    return message('AI-assisted help (approved feature guidance): '+answer)


def run(actor,key,authorize):
    excerpt,question=reference(key)
    from cwic.model_policy_r99 import configured_policy,verify_installed
    from cwic.model_admission_r96 import admission
    from cwic.inference_gateway_r136 import scope
    from cwic.model_circuit_r127 import model_attempt
    from cwic.inference_budget_r158 import optional_authority
    from cwic.academic_generation_r90 import generate
    from .assessment_guard_r147 import active
    from .support_chat_r180 import student
    policy=configured_policy()
    if policy is None:return None
    account=str(actor.pk)
    def check():
        if authorize() is not True or str(student(actor).pk)!=account or active(actor) or configured_policy()!=policy:raise PermissionError('Optional support unavailable')
        optional_authority('support_optional',account)
        return True
    check()
    with admission('support_optional',authorize=check) as fence:
        check();verify_installed(policy)
        with scope('support_optional',policy['model'],fence=fence,authorize=check,maximum=3,policy=policy,account=account):
            with model_attempt():
                draft=generate(policy['model'],excerpt,question,'explain',check=check)
                verify_installed(policy);check()
        check()
    return checked_answer(key,draft)
