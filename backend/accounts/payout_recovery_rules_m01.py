"""Integer-kobo withdrawal recovery rules; no bank calls or money movement."""

def exposure(qualified, paid, reserved):
    if any(type(n) is not int or n < 0 for n in (qualified, paid, reserved)):
        raise ValueError('Invalid recovery inputs')
    debt=max(0,paid-qualified)
    shortfall=max(0,reserved-max(0,qualified-paid))
    return {'paid_recovery_kobo':debt,'reservation_shortfall_kobo':shortfall,
            'transfer_ready_kobo':max(0,qualified-paid),'recovery_hold_kobo':debt+shortfall}


def verify_binding(payload, *, withdrawal_id, digest, bank, evidence):
    return isinstance(payload,dict) and payload.get('withdrawal')==withdrawal_id and payload.get('destination_digest')==digest and payload.get('bank')==bank and payload.get('evidence')==evidence and payload.get('method') in ('bank_name_enquiry','bank_verified_document','paystack_account_resolve')
