"""Explicit feature adapters share one gateway; deterministic samples never invoke a model."""
from .feature_gateway_r158 import generation_features
from .academic_generation_r90 import validate_request

labels={'assistant':'Academic Assistant','coach':'Academic Coach','smart_notes':'Smart Notes','study_material':'Study Material','mock':'Practice Questions','recall':'Smart Recall','exam_rescue':'Exam Rescue','free_promo':'Free promotional study sample'}

def public_origin(value):
    if not isinstance(value,str) or value not in labels:raise ValueError('Unknown academic feature')
    return value

def feature_request(origin,data):
    public_origin(origin)
    if isinstance(data,dict) and data.get("excerpt")=="":
        from .tutor_rules_r181 import general_request
        question,mode=general_request(data,plus=origin!="free_promo")
        if mode not in {"explain","practice"}:raise ValueError("Use Campus AI for advanced study modes")
        result=("",question,mode)
    else:result=validate_request(data)
    if origin in {'mock','recall'} and result[2]!='practice':raise ValueError('Practice mode required')
    return result

def feature_access(user,origin):
    if origin == 'free_promo':
        from .feature_gateway_r158 import generation_owner
        return generation_owner(user,origin) is not None
    from accounts.academic_workspace_r141 import fresh_user
    from accounts.assessment_guard_r147 import require_inactive
    try:
        for feature in generation_features(public_origin(origin)):user=fresh_user(user,feature)
        require_inactive(user)
        return True
    except PermissionError:return False

def sample(origin):
    public_origin(origin)
    # Fixed authored samples, not model invocations or private records.
    examples={
        'free_promo':('A force of 10 newtons acts on an object of mass 2 kilograms. Acceleration equals force divided by mass.','Explain how to calculate acceleration from this excerpt.','Acceleration is force divided by mass, so 10 N divided by 2 kg gives 5 m/s².'),
        'coach':('A student has 30 minutes: review notes for 10 minutes and practise for 20 minutes.','How should the student divide the session?','10 minutes reviewing notes; 20 minutes practising.'),
        'exam_rescue':('An examination is tomorrow. The student has two weak topics and 60 minutes of available study time.','What can the student prioritise?','Review the two weak topics, then practise retrieval within the available hour.'),
        'smart_notes':('A force of 10 newtons acts on an object of mass 2 kilograms. Acceleration equals force divided by mass.','What is the acceleration?','5 metres per second squared.'),
        'study_material':('Heat flows spontaneously from a warmer object to a cooler object until thermal equilibrium.','Explain the direction of heat flow.','From the warmer object to the cooler object until equilibrium.'),
    }
    excerpt,question,answer=examples.get(origin,('Water freezes at zero degrees Celsius at standard atmospheric pressure.','Fill in the blank: Water freezes at ____ degrees Celsius at standard atmospheric pressure.','zero'))
    return {'excerpt':excerpt,'question':question,'answer':answer,'generated':False}
