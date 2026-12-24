"""Strict Google Pub/Sub notification envelope parser. Not entitlement evidence."""
import base64
import json
from .commerce_rules_m01 import PACKAGE,token_digest


def parse_push(raw, expected_subscription):
    if not isinstance(raw,bytes) or not raw or len(raw)>32768 or not expected_subscription:
        raise ValueError('Invalid notification envelope')
    envelope=json.loads(raw)
    if not isinstance(envelope,dict) or envelope.get('subscription')!=expected_subscription:
        raise ValueError('Unexpected Pub/Sub subscription')
    msg=envelope.get('message')
    if not isinstance(msg,dict):raise ValueError('Missing Pub/Sub message')
    message_id=msg.get('messageId')
    if not isinstance(message_id,str) or not message_id.isascii() or not 1<=len(message_id)<=120:raise ValueError('Invalid message ID')
    encoded=msg.get('data')
    if not isinstance(encoded,str) or len(encoded)>24000:raise ValueError('Invalid notification data')
    data=json.loads(base64.b64decode(encoded,validate=True))
    if not isinstance(data,dict) or data.get('packageName')!=PACKAGE:raise ValueError('Unexpected application')
    kinds=[key for key in ('testNotification','subscriptionNotification','voidedPurchaseNotification','oneTimeProductNotification') if key in data]
    if len(kinds)!=1 or not isinstance(data[kinds[0]],dict):raise ValueError('Unsupported notification')
    kind=kinds[0]
    if kind=='testNotification':return {'message_id':message_id,'kind':'test'}
    if kind not in ('subscriptionNotification','voidedPurchaseNotification'):raise ValueError('Unsupported purchase type')
    notification=data[kind];token=notification.get('purchaseToken');digest=token_digest(token)
    return {'message_id':message_id,'kind':kind,'token':token,'digest':digest}
