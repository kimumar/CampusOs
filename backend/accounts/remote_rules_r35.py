"""Pure M11 validation; no remote text is executable or a permission grant."""
def content_text(data,allowed):
    if not isinstance(data,dict) or not set(data)<=set(allowed):raise ValueError('Unknown contextual notice')
    result={}
    for key,value in data.items():
        if not isinstance(value,str) or not 1<=len(value.strip())<=2000 or any(ord(c)<32 and c not in '\n\t' for c in value):raise ValueError('Invalid contextual notice')
        result[key]=value.strip()
    return result

# Existing optional categories plus explicitly classified new discretionary streams.
# Security, verification, receipt, rights and mandatory service messages are not marketing.
EXTRA_CATEGORIES=frozenset({'academic','insight','subscription_reminder','ambassador_report','service_notice'})
