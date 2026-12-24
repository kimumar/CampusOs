"""Bounded deterministic practice preview; no answer/explanation or grading tool."""
from .assistant_contract_r136 import ContractDenied,validate_tool


def read(name,args,authority,current,*,user):
    validate_tool(name,args,authority,current)
    if name!='assessment.sample.read' or not getattr(user,'is_authenticated',False) or str(user.pk)!=current.account:raise ContractDenied('Account or tool changed')
    from accounts import question_catalogue_m02 as bank
    from django.urls import reverse
    try:data,_=bank.page(user,limit=args['limit'],mode='sample')
    except PermissionError:raise ContractDenied('Practice unavailable') from None
    # Return only a safe projection; no answer keys, scoring, assessment IDs or generation.
    return {'kind':'practice_sample','generated':False,'questions':[{'question':q['question'],'options':q['options'],'topic':q['topic'],'course_code':q['course_code']} for q in data['questions']], 'url':reverse('cw_student_practice_r147')+'?mode=sample','notice':'Open the question bank to submit answers against your shared allowance. No answer keys are available in chat.'}
