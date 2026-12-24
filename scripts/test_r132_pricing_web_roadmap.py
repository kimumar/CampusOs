import ast,json,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class R132PricingWebRoadmap(unittest.TestCase):
    def test_prospective_defaults_and_historical_amount(self):
        source=ROOT/'backend/accounts/pricing_m09_r30.py'
        values={}
        exec(compile(source.read_text(),str(source),'exec'),values)
        self.assertEqual((values['INTRO_KOBO'],values['MONTHLY_KOBO'],values['LEGACY_MONTHLY_KOBO']),(30000,70000,100000))
        self.assertTrue(values['standard_paid_amount'](100000,intro=False))
        self.assertFalse(values['standard_paid_amount'](100000,intro=True))
        models=ast.parse((ROOT/'backend/accounts/models.py').read_text())
        for name,field in [('CommerceRenewalM01','plan_amount_kobo'),('GooglePurchaseReservationM01','monthly_price_kobo')]:
            cls=next(x for x in models.body if isinstance(x,ast.ClassDef) and x.name==name)
            node=next(x for x in cls.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id==field for t in x.targets))
            self.assertEqual(ast.unparse(next(k.value for k in node.value.keywords if k.arg=='default')),'MONTHLY_KOBO')
    def test_migration_defaults_only(self):
        m=ast.parse((ROOT/'backend/accounts/migrations/0067_approved_price_defaults_r132.py').read_text())
        operations=next(x.value for c in m.body if isinstance(c,ast.ClassDef) for x in c.body if isinstance(x,ast.Assign) and x.targets[0].id=='operations')
        self.assertEqual(len(operations.elts),2)
        for op in operations.elts:
            self.assertEqual(ast.unparse(op.func),'migrations.AlterField')
            field=next(k.value for k in op.keywords if k.arg=='field')
            self.assertEqual(next(k.value.value for k in field.keywords if k.arg=='default'),70000)
    def test_roadmap_fixed_order_and_cap(self):
        w=json.loads((ROOT/'handoff/APPROVED_WEB_PWA_ROADMAP_R132.json').read_text())
        self.assertEqual(w['development_order'],[f'M{i}' for i in range(17,33)])
        self.assertEqual(set(w['milestones']),set(w['development_order']))
        self.assertEqual(w['monthly_infrastructure_ceiling_kobo'],500000)
        self.assertFalse(w['automatic_paid_services_or_overages'])
        self.assertFalse(w['web_implementation_claimed'])
        self.assertTrue(w['reuse_existing_infrastructure'])
        self.assertEqual(w['recurring_price_kobo'],70000)
