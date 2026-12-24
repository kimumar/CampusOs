"""M27E registration only; M28A replaces the actual model transport and identity."""
MODEL='qwen3.5:4b-q4_K_M'
DEFAULT={'model':MODEL,'context_tokens':4096,'normal_tokens':512,'extended_tokens':1024,'thinking':False,'concurrency':1,'loaded_models':1,'memory_mib':4096,'generation_enabled':False,'image_understanding':False,'visual_drawings':False,'budget_warning_pct':70,'budget_critical_pct':85}

def validate(raw, *, stored=False):
    if type(raw) is not dict or set(raw)!=set(DEFAULT):raise ValueError('Complete replacement policy required')
    if raw['model']!=MODEL:raise ValueError('Only selected Qwen3.5-4B Q4_K_M variant permitted')
    for k in ('thinking','generation_enabled','image_understanding','visual_drawings'):
        if type(raw[k]) is not bool:raise ValueError('Explicit boolean required')
    if raw['thinking'] is not False:raise ValueError('Thinking must remain disabled')
    if (raw['image_understanding'] or raw['visual_drawings']) and not raw['generation_enabled']:raise ValueError('Generation must be enabled for visual features')
    if raw['generation_enabled'] and not stored:
        from cwic.model_policy_r99 import replacement_policy
        policy=replacement_policy()
        if policy is None or (raw['image_understanding'] and policy.get('vision_verified') is not True):raise ValueError('Replacement runtime not accepted')
    for k,lo,hi in [('context_tokens',512,4096),('normal_tokens',64,512),('extended_tokens',64,1024),('concurrency',1,1),('loaded_models',1,1),('memory_mib',1024,4096),('budget_warning_pct',1,98),('budget_critical_pct',2,99)]:
        if type(raw[k]) is not int or not lo<=raw[k]<=hi:raise ValueError('Invalid '+k)
    if not raw['normal_tokens']<=raw['extended_tokens']<=raw['context_tokens'] or raw['budget_warning_pct']>=raw['budget_critical_pct']:raise ValueError('Invalid policy bounds')
    return dict(raw)

def require_transport():
    from cwic.model_policy_r99 import configured_policy
    policy=configured_policy()
    if policy is None or policy.get('model')!=MODEL:
        raise ValueError('Generative AI suspended pending exclusive Qwen3.5 replacement acceptance')
    return policy
