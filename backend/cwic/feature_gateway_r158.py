"""One typed intelligence routing boundary. Routine tools never invoke a model.
Feature-specific generation UI/adapters are activated only in their assigned
M24C/M24D units. No public/client-selected model or quota lane.
"""
from types import MappingProxyType

GENERATION_REQUIREMENTS=MappingProxyType({
    'assistant':('academic_coach','study'),
    'coach':('academic_coach','study'),
    'study_material':('academic_coach','study','smart_notes'),
    'smart_notes':('academic_coach','study','smart_notes'),
    'mock':('academic_coach','study','questions'),
    'recall':('academic_coach','study','recall'),
    'exam_rescue':('academic_coach','study','exam_rescue'),
    'chat':('academic_coach','study'),
    'free_promo':('academic_coach','study'),
})
ACTIVE_GENERATION_ORIGINS=frozenset(GENERATION_REQUIREMENTS)


def generation_features(origin):
    if not isinstance(origin,str) or origin not in ACTIVE_GENERATION_ORIGINS:
        raise ValueError('Generation adapter not enabled')
    return GENERATION_REQUIREMENTS[origin]


def generation_owner(user,origin='assistant'):
    features=generation_features(origin)
    if not getattr(user,'is_authenticated',False):return None
    from accounts.assessment_guard_r147 import active
    from accounts.remote_enforcement_m11_r36 import pending_required
    from accounts.remote_enforcement_rules_r36 import ACADEMIC_SWITCHES,feature_legal_keys
    from accounts.closure_rules_r40 import feature_allowed
    from .access056 import decisions
    current=user.__class__.objects.filter(pk=user.pk,is_active=True,email_verified=True).first()
    if current is None or current.is_staff or current.is_superuser or active(current):return None
    if origin == 'free_promo':
        # R286-OWNER1: never authorize this historical adapter.
        return None
    from .generation_entitlement_r99 import eligible
    if not eligible(current):return None
    state=decisions(current)
    if state.get('paid_access') is not True:return None
    if not all(feature_allowed(state,feature,ACADEMIC_SWITCHES) for feature in features):return None
    keys=set().union(*(feature_legal_keys(feature) for feature in features))
    if pending_required(current,keys):return None
    return current


def typed_route(name,args,authority,current):
    from .assistant_contract_r136 import validate_tool
    spec=validate_tool(name,args,authority,current)
    return 'confirmation' if spec.confirms else 'deterministic'
