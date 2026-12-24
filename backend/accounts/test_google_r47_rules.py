import unittest,csv,io
from .google_earnings_csv_r47 import parse,cumulative,HEADERS
from .google_itemised_promotion_r47 import discount_lines
from .google_itemised_rules_r46 import order_lines
from .commerce_rules_m01 import PACKAGE,PRODUCT,BASE_PLAN,token_digest
from .google_order_rules_m01 import observe_order
from .test_google_r46_itemised_rules import BASE,PART,START,END,HALF
from cwic.policy import balanced_posting

OID='GPA.1234-1234-1234-12345'
def report(rows,**overrides):
    fields=sorted(HEADERS|{'Refund Type'});f=io.StringIO();writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
    for kind,amount in rows:
        row={'Description':OID,'Transaction Type':kind,'Package ID':PACKAGE,'Product Type':'Subscription','SKU ID':PRODUCT,'Buyer Currency':'NGN','Merchant Currency':'NGN','Amount (Buyer Currency)':amount,'Amount (Merchant Currency)':amount,'Refund Type':''};row.update(overrides);writer.writerow(row)
    return f.getvalue().encode()

class R47Rules(unittest.TestCase):
    def test_csv_charge_tax_fee(self):
        self.assertEqual(cumulative(None,parse(report([('Charge','700'),('Tax','-50'),('Google fee','-100')]))[OID]),BASE)
    def test_csv_monthly_refund(self):
        data=report([('Charge refund','-350'),('Tax refund','25'),('Google fee refund','50')]);self.assertEqual(cumulative(BASE,parse(data)[OID]),PART)
    def test_csv_tax_refund_as_tax_row(self):
        data=report([('Charge refund','-350'),('Tax','25'),('Google fee refund','50')],**{'Refund Type':'Partial'});self.assertEqual(cumulative(BASE,parse(data)[OID]),PART)
    def test_csv_utf16(self):
        data=report([('Charge','700'),('Tax','-50'),('Google fee','-100')]);self.assertEqual(cumulative(None,parse(data.decode().encode('utf-16'))[OID]),BASE)
    def test_bad_currency_product_amount_and_adjustment(self):
        for data in (report([('Charge','1')],**{'Merchant Currency':'USD'}),report([('Charge','1')],**{'Package ID':'wrong'}),report([('Charge','1.001')]),report([('Adjustment','1')]),report([('Google fee','5')]),b'no,headers\n'):
            with self.subTest(data=data),self.assertRaises(ValueError):parse(data)
    def test_duplicate_charge_rejected_by_provider_total_or_transition(self):
        from .google_itemised_rules_r46 import transitions
        delta=parse(report([('Charge','700'),('Tax','-50'),('Google fee','-100')]))[OID]
        with self.assertRaises(ValueError):transitions(BASE,cumulative(BASE,delta))
    def test_promotion_first_and_partial(self):
        q={'base_kobo':100000,'discount_kobo':30000,'charged_kobo':70000}
        lines,target=discount_lines(q,None,BASE);self.assertEqual(target,0);self.assertEqual(lines,[('subscription_discount_expense',30000,0),('subscription_revenue',0,30000)])
        extra,target=discount_lines(q,BASE,PART);self.assertEqual(target,15000);self.assertEqual(extra,[('subscription_revenue',15000,0),('subscription_discount_expense',0,15000)])
        base,_,_=order_lines(BASE,PART,32500,START,END,HALF);balanced_posting(base+extra)
    def test_promo_first_refunded(self):
        q={'base_kobo':100000,'discount_kobo':30000,'charged_kobo':70000}
        lines,target=discount_lines(q,None,PART);self.assertEqual(target,15000);balanced_posting(lines)
        self.assertEqual(sum(d-c for a,d,c in lines if a=='subscription_discount_expense'),15000)
    def test_promo_wrong_charge_rejected(self):
        with self.assertRaises(ValueError):discount_lines({'base_kobo':100000,'discount_kobo':30000,'charged_kobo':40000},None,BASE)
    def test_proration_requires_explicit_review_gate(self):
        raw={'orderId':OID,'purchaseToken':'test-token','state':'PROCESSED','total':{'currencyCode':'NGN','units':'123'},'tax':{'currencyCode':'NGN','units':'0'},'lastEventTime':START.isoformat(),'lineItems':[{'productId':PRODUCT,'subscriptionDetails':{'basePlanId':BASE_PLAN,'offerPhaseDetails':{'prorationPeriodDetails':{}},'servicePeriodStartTime':START.isoformat(),'servicePeriodEndTime':HALF.isoformat()}}]}
        with self.assertRaises(ValueError):observe_order(raw,order_id=OID,digest=token_digest('test-token'))
        parsed=observe_order(raw,order_id=OID,digest=token_digest('test-token'),allow_proration=True);self.assertEqual(parsed['amount_kobo'],12300);self.assertEqual(parsed['service_end'],HALF);self.assertFalse(parsed['intro'])
