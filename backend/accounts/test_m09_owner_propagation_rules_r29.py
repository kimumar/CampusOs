import json
import unittest
from .business_forms_m09 import owner_editor, owner_config, LOCKED_PRICING
from .business_rules_m09 import defaults, programme_values, forecast, commission, campus, profit, commercial, achievement
from .commerce_closure_rules_m01 import invoice_candidates, matched_invoice

class M09OwnerRules(unittest.TestCase):
    def payload(self,p):
        return {f['key']:('yes' if f['kind']=='checkbox' else f['value']) for f in owner_editor(p) if f['kind']!='checkbox' or f['value']}
    def test_prices_removed_from_typed_form_and_forgery_refused(self):
        for amount in (50000,70000,100000,150000):
            with self.subTest(amount=amount):
                p=defaults();p['monthly_price_kobo']=amount
                data=self.payload(p)
                self.assertFalse(set(data)&set(LOCKED_PRICING))
                self.assertEqual(owner_config(data,p,typed=True),p)
                data['monthly_price_kobo']='700'
                with self.assertRaises(ValueError):owner_config(data,p,typed=True)
    def test_raw_post_cannot_change_or_reset_prices(self):
        p=defaults();p['monthly_price_kobo']=70000
        data=dict(p);data.pop('monthly_price_kobo')
        self.assertEqual(owner_config({'configuration':json.dumps(data)},p,typed=False),p)
        for v in (100000,70000.0,True):
            data['monthly_price_kobo']=v
            with self.assertRaises(ValueError):owner_config({'configuration':json.dumps(data)},p,typed=False)
        with self.assertRaises(ValueError):owner_config({'configuration':'{}'},p,typed=False)
    def test_change_every_financial_component(self):
        p=defaults();p.update(ordinary_commissions=[6000,12000],ambassador_commissions=[8000,15000],retention_rewards=[[2,3000]],achievement_tiers=[[3,20000]],achievement_paid_periods=2,achievement_window_months=6,founding_years=4,campus_share_bps=800,annual_profit_share_bps=1000,profit_individual_bps=7000,minimum_payout_kobo=150000,incentive_target_bps=1000)
        p['commercial_bps']['sponsorship']=900;p['role_share_bps']={'lead':4000,'growth':1500,'media':1500,'partnerships':1500,'community':1500}
        edited=owner_config(self.payload(p),defaults(),typed=True)
        self.assertEqual(edited,p)
        self.assertEqual(commission(edited,2,True),18000)
        self.assertEqual(achievement(edited,3)['increment_kobo'],20000)
        self.assertEqual(campus(edited,100000)['allocations_kobo']['lead'],3200)
        self.assertEqual(profit(edited,100000)['individual_kobo'],7000)
        self.assertEqual(commercial(edited,'sponsorship',100000),9000)
        self.assertEqual(programme_values(edited,'unified_withdrawals')['minimum_payout_kobo'],150000)
        self.assertEqual(forecast(edited,1,12,10000,0,0)['incentive_target_bps'],1000)
    def test_verified_agreement_amount_not_current_catalogue(self):
        for amount in (50000,70000,100000,150000):
            row={'invoice_code':'INV_test','transaction':321,'domain':'live','paid':True,'amount':amount}
            subscription={'invoices':[row]}
            self.assertEqual(matched_invoice(subscription,'INV_test',321,amount_kobo=amount),row)
            with self.assertRaises(ValueError):invoice_candidates(subscription,amount_kobo=amount+100)

    def test_profit_allocation_uses_frozen_configured_split(self):
        from .financial_core_rules_m14 import profit_allocation_components
        p=defaults();p['profit_individual_bps']=7000
        rows=[{'appointment_id':1,'amount_kobo':6000,'individual_kobo':5000,'team_kobo':1000},
              {'appointment_id':2,'amount_kobo':4000,'individual_kobo':2000,'team_kobo':2000}]
        self.assertEqual(profit_allocation_components(10000,p,rows),{'individual_kobo':7000,'team_kobo':3000})
        with self.assertRaises(ValueError):profit_allocation_components(10000,defaults(),rows)
        self.assertEqual(profit_allocation_components(0,p,[]),{'individual_kobo':0,'team_kobo':0})
