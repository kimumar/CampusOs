import ast
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from accounts.dashboard_sync_rules_m16 import snapshot_digest, freshness, bounded_rows, json_safe


class DashboardSyncRulesTests(unittest.TestCase):
    def test_snapshot_digest_is_order_independent_and_excludes_own_digest(self):
        a={'schema_version':1,'metrics':{'b':2,'a':1}}
        b={'metrics':{'a':1,'b':2},'schema_version':1,'snapshot_sha256':'ignored'}
        self.assertEqual(snapshot_digest(a),snapshot_digest(b))
        self.assertEqual(len(snapshot_digest(a)),64)

    def test_freshness_requires_aware_timestamp_and_bounded_age(self):
        now=datetime.now(timezone.utc)
        self.assertEqual(freshness(now-timedelta(seconds=30),now),'fresh')
        self.assertEqual(freshness(now-timedelta(seconds=90),now),'stale')
        self.assertEqual(freshness(datetime.now(),now),'unknown')
        with self.assertRaises(ValueError):freshness(now,now,0)


    def test_snapshot_digest_supports_database_native_values(self):
        now=datetime(2026,12,7,10,0,tzinfo=timezone.utc)
        payload={'generated_at':now,'amount':Decimal('12.50'),'nested':{'items':[now.date()]}}
        normalized=json_safe(payload)
        self.assertEqual(normalized['generated_at'],now.isoformat())
        self.assertEqual(normalized['amount'],'12.50')
        self.assertEqual(len(snapshot_digest(payload)),64)

    def test_bounded_rows(self):
        self.assertEqual(bounded_rows(100),100)
        with self.assertRaises(ValueError):bounded_rows(101)

    def test_owner_and_student_dashboards_share_versioned_snapshot_contract(self):
        service=(ROOT/'backend/accounts/dashboard_sync_m16.py').read_text()
        business=(ROOT/'backend/accounts/business_m09.py').read_text()
        mobile=(ROOT/'mobile/lib/screens/ambassador_m16_screen.dart').read_text()
        urls=(ROOT/'backend/config/urls.py').read_text()
        for token in ('snapshot_sha256','policy','subscriptions','ambassadors','rewards','withdrawals','commercial','operations','private, no-store'):
            self.assertIn(token,service)
        self.assertIn("'dashboard_sync':dashboard",business)
        self.assertIn('dashboardSyncCard()',mobile)
        self.assertIn('cw_owner_dashboard_api_m16',urls)
        self.assertIn('cw_owner_dashboard_m16',urls)

    def test_owner_api_is_mfa_gated_and_read_only(self):
        source=(ROOT/'backend/accounts/dashboard_sync_m16.py').read_text()
        self.assertIn('if not fresh(request):',source)
        self.assertIn('@require_GET',source)
        funcs={n.name:n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef)}
        for name in ('owner_dashboard_api','owner_dashboard_page'):
            fn=funcs[name]; body=ast.get_source_segment(source,fn)
            self.assertIn('require_GET',[ast.unparse(d) for d in fn.decorator_list])
            self.assertIn('if not owner(request):',body)
            self.assertIn('if not fresh(request):',body)
            self.assertIn('owner_snapshot()',body)
            self.assertNotIn('transaction.atomic',body)
        for name in ('owner_dashboard_api','owner_dashboard_page','owner_snapshot'):
            calls=[ast.unparse(n.func) for n in ast.walk(funcs[name]) if isinstance(n,ast.Call)]
            self.assertFalse(any(c.split('.')[-1] in ('save','create','get_or_create','update_or_create','delete','post_journal','bulk_create','bulk_update') for c in calls),name)

if __name__=='__main__':unittest.main()
