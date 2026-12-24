import base64,json,unittest
from .rtdn_rules_m01 import parse_push
from .commerce_rules_m01 import PACKAGE,token_digest

class RTDNRules(unittest.TestCase):
    sub='projects/test/subscriptions/campus-walk'
    def raw(self, data, sub=None):
        return json.dumps({'subscription':sub or self.sub,'message':{'messageId':'123','data':base64.b64encode(json.dumps(data).encode()).decode()}}).encode()
    def test_test_message(self):self.assertEqual(parse_push(self.raw({'packageName':PACKAGE,'testNotification':{}}),self.sub)['kind'],'test')
    def test_subscription(self):
        row=parse_push(self.raw({'packageName':PACKAGE,'subscriptionNotification':{'purchaseToken':'test-token'}}),self.sub)
        self.assertEqual(row['digest'],token_digest('test-token'))
    def test_wrong_package_or_subscription(self):
        for raw in [self.raw({'packageName':'wrong','testNotification':{}}),self.raw({'packageName':PACKAGE,'testNotification':{}},'wrong')]:
            with self.assertRaises(ValueError):parse_push(raw,self.sub)
    def test_unsupported_or_missing_token(self):
        for data in [{'packageName':PACKAGE,'oneTimeProductNotification':{}},{'packageName':PACKAGE,'subscriptionNotification':{}},{'packageName':PACKAGE,'testNotification':{},'subscriptionNotification':{}}]:
            with self.assertRaises(ValueError):parse_push(self.raw(data),self.sub)
    def test_malformed_envelope(self):
        for raw in [b'',b'x'*32769,b'[]',b'{"subscription":"x"}']:
            with self.assertRaises(ValueError):parse_push(raw,self.sub)
