"""Report math is descriptive and never a payout or ranking authority."""
FINANCIAL_KEYS=('payments','gross_kobo','bank_net_kobo','recorded_refund_gross_kobo')

def combine_provider_totals(target,source):
    for provider,values in source.items():
        if provider not in ('google','paystack') or set(values)!=set(FINANCIAL_KEYS) or any(type(v) is not int or v<0 for v in values.values()):raise ValueError('Invalid reporting totals')
        if values['bank_net_kobo']>values['gross_kobo'] or values['recorded_refund_gross_kobo']>values['gross_kobo']:raise ValueError('Invalid monetary evidence')
        out=target.setdefault(provider,dict.fromkeys(FINANCIAL_KEYS,0))
        for key in FINANCIAL_KEYS:out[key]+=values[key]
    return target


def campus_rows(individuals):
    campuses={}
    for row in individuals:
        item=campuses.setdefault(row['university'],{'university':row['university'],'score':0,'metrics':{},'subscription_evidence':{},'commercial_gross_kobo':0,'conversion_review_count':0})
        item['score']+=row['score'];item['commercial_gross_kobo']+=row['gross_collected_kobo'];item['conversion_review_count']+=row['conversion_review_count']
        for key,v in row['metrics'].items():item['metrics'][key]=item['metrics'].get(key,0)+v
        combine_provider_totals(item['subscription_evidence'],row['subscription_evidence'])
        if 'commercial_evidence' in row:
            totals=item.setdefault('commercial_evidence',{})
            for k,v in row['commercial_evidence'].items():totals[k]=totals.get(k,0)+v
    return sorted(campuses.values(),key=lambda x:(-x['score'],x['university']))
