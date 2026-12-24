"""Compare source identity and authorization context across network retrieval."""
FIELDS=('pk','feed_url','feed_format','allowed_hosts','auto_managed','approved','owner_blocked','permission_digest','permission_expires')
def same_source(before,after):
    return all(getattr(before,key)==getattr(after,key) for key in FIELDS)


def same_recruitment_probe(before_source,before_evidence,after_source,after_evidence):
    """Fence changed approval, evidence and concurrently completed probes."""
    source_fields=('pk','base_url','access_method','enabled','distribution_permitted','terms_checked_at')
    evidence_fields=('pk','source_id','details','status','permission_url','permission_note','permission_expires','last_probe')
    return all(getattr(before_source,k)==getattr(after_source,k) for k in source_fields) and all(getattr(before_evidence,k)==getattr(after_evidence,k) for k in evidence_fields)
