"""Portable synthetic fixtures only; no provider network, Django or real settlement."""
import hashlib, hmac, json, unittest
from unittest.mock import patch
from accounts import opay_contract_m51a as op

class ContractTests(unittest.TestCase):
    def setUp(self):
        self.q=op.Quote('cw_'+'a'*32,30000,'42','transfer')
        self.secret='synthetic-test-secret'
        self.data={'reference':self.q.reference,'orderNo':'123456789','status':'PENDING','amount':{'currency':'NGN','total':30000},'nextAction':{'actionType':'TRANSFER_ACCOUNT','transferAccountNumber':'0123456789','transferBankName':'Fixture Bank','expiredTimestamp':2000000000}}
        self.payload={'amount':'30000','currency':'NGN','reference':self.q.reference,'status':'SUCCESS','timestamp':'2026-12-14T00:00:00Z','token':'123456789','transactionId':'123456789','refunded':False}
    def response(self, **changes):
        return json.dumps({'code':'00000','data':self.data|changes}).encode()
    def envelope(self, p=None):
        p=self.payload if p is None else p
        # Independent literal format, not using implementation's message builder.
        msg='{Amount:"%s",Currency:"%s",Reference:"%s",Refunded:%s,Status:"%s",Timestamp:"%s",Token:"%s",TransactionID:"%s"}'%(p['amount'],p['currency'],p['reference'],'t' if p['refunded'] else 'f',p['status'],p['timestamp'],p['token'],p['transactionId'])
        return {'payload':p,'type':'transaction-status','sha512':hmac.new(self.secret.encode(),msg.encode(),hashlib.sha3_512).hexdigest()}
    def test_transfer(self):
        state,instructions=op.payment_instructions(self.response(),self.q)
        self.assertEqual(state.order_no,'123456789');self.assertEqual(instructions['account_number'],'0123456789')
    def test_wallet(self):
        q=op.Quote(self.q.reference,30000,'42','wallet')
        state,instructions=op.payment_instructions(self.response(nextAction={'actionType':'SCAN_QR_CODE','qrCode':'fixture QR payload'}),q)
        self.assertEqual(instructions,{'qr_text':'fixture QR payload'})
    def test_requests(self):
        for method,expected in op.METHODS.items():
            q=op.Quote(self.q.reference,70000,'42',method)
            p=op.create_payload(q,'https://example.invalid/callback',product_name='Subscription')
            self.assertEqual(p['payMethod'],expected);self.assertEqual(p['amount']['total'],70000)
            self.assertEqual(p['userInfo'],{'userId':'42'})
        body=op.request_body({'reference':'x','country':'NG'})
        self.assertEqual(body,b'{"country":"NG","reference":"x"}')
        self.assertEqual(op.request_signature(body,self.secret),hmac.new(self.secret.encode(),body,hashlib.sha512).hexdigest())
    def test_disabled_missing_credentials(self):
        for m,s,e in [('1',self.secret,False),('',self.secret,True),('1','',True),('1',self.secret,1)]:
            with self.subTest(m=m,e=e),self.assertRaises(op.OPayContractError):op.SandboxCredentials(m,s,e)
    def test_invalid_quote(self):
        for a in (0,-1,True,30000.0,'30000'):
            with self.assertRaises(op.OPayContractError):op.Quote(self.q.reference,a,'42','wallet')
        with self.assertRaises(op.OPayContractError):op.Quote(self.q.reference,30000,'42','recurring')
    def test_untrusted_callback_url(self):
        for url in ('http://example.invalid','https://user:pass@example.invalid','https://example.invalid:123','https://example.invalid/#x'):
            with self.assertRaises(op.OPayContractError):op.create_payload(self.q,url,product_name='Subscription')
    def test_receipt_mismatch(self):
        for changes in ({'amount':{'total':70000,'currency':'NGN'}},{'amount':{'total':30000,'currency':'USD'}},{'amount':{'total':True,'currency':'NGN'}},{'reference':'other'},{'orderNo':'foreign'},{'status':'success'},{'status':[]},{'isVoided':'false'}):
            with self.subTest(changes=changes),self.assertRaises(op.OPayContractError):op.parse_status(self.response(**changes),self.q,'123456789')
        with self.assertRaises(op.OPayContractError):op.parse_status(self.response(),self.q,'987654321')
    def test_invalid_json_duplicate(self):
        for raw in (b'{"code":"00000","code":"00000"}',b'null',b'{"x":NaN}',b'x'*65537):
            with self.assertRaises(op.OPayContractError):op.parse_status(raw,self.q)
    def test_callback_and_independent_status(self):
        raw=json.dumps(self.envelope()).encode(); signed=op.authenticated_callback(raw,self.secret)
        status=op.parse_status(self.response(status='SUCCESS'),self.q,'123456789')
        self.assertEqual(op.corroborate_callback(signed,status,self.q,'123456789'),status)
        self.assertEqual(op.authenticated_callback(raw,self.secret),signed) # replay validation alone is not settlement
    def test_invalid_signature_and_tampering(self):
        for field,value in [('amount','70000'),('reference','other'),('transactionId','999'),('status','FAIL'),('refunded',True)]:
            envelope=self.envelope();envelope['payload']=dict(self.payload,**{field:value})
            with self.assertRaises(op.OPayContractError):op.authenticated_callback(json.dumps(envelope).encode(),self.secret)
        with self.assertRaises(op.OPayContractError):op.authenticated_callback(json.dumps(self.envelope()).encode(),'wrong')
    def test_unsigned_fields_not_authoritative(self):
        envelope=self.envelope();envelope['payload']=dict(self.payload,fee='1',country='XX',instrumentType='fake')
        signed=op.authenticated_callback(json.dumps(envelope).encode(),self.secret)
        self.assertNotIn('fee',signed);self.assertNotIn('country',signed);self.assertNotIn('instrumentType',signed)
    def test_refund_void_and_failed_status_not_success(self):
        signed=op.authenticated_callback(json.dumps(self.envelope()).encode(),self.secret)
        for changes in ({'status':'FAIL'},{'status':'PENDING'},{'status':'CLOSE'},{'status':'SUCCESS','isVoided':True}):
            status=op.parse_status(self.response(**changes),self.q,'123456789')
            with self.assertRaises(op.OPayContractError):op.corroborate_callback(signed,status,self.q,'123456789')
        refund=op.authenticated_callback(json.dumps(self.envelope(dict(self.payload,refunded=True))).encode(),self.secret)
        with self.assertRaises(op.OPayContractError):op.corroborate_callback(refund,op.parse_status(self.response(status='SUCCESS'),self.q),self.q,'123456789')
    def test_sandbox_client_calls_contract_only(self):
        client=op.SandboxClient(op.SandboxCredentials('123',self.secret,True))
        self.assertNotIn(self.secret,repr(client._credentials))
        with patch.object(client,'_post',return_value=self.response()) as post:
            client.create(self.q,'https://example.invalid/callback',product_name='Subscription')
            self.assertEqual(post.call_args.args[0],'payment/create')
            client.status(self.q,'123456789');self.assertEqual(post.call_args.args,('cashier/status',{'country':'NG','reference':self.q.reference}))
    def test_wrong_action(self):
        with self.assertRaises(op.OPayContractError):op.payment_instructions(self.response(nextAction={'actionType':'SCAN_QR_CODE','qrCode':'x'}),self.q)
