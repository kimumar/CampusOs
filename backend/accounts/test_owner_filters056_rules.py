import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock
from urllib.parse import urlsplit,parse_qs
from accounts.owner_filters056 import parse,link,period,status_for,university_code

class OwnerFilterRules056(unittest.TestCase):
    def test_invalid_filters_default(self):
        self.assertEqual(parse({'window':'999999','theme':'<script>','university':'../foo'}),parse({}))
    def test_carry_only_safe_filters(self):
        f=parse({'window':'7','theme':'light','university':'landmark','next':'https://evil.test','id':'1'})
        self.assertEqual(parse_qs(urlsplit(link('/control/boards/registry/',f,scope=True)).query),{'window':['7'],'theme':['light'],'university':['landmark']})
        self.assertNotIn('university',link('/control/boards/growth/',f))
        self.assertNotIn('next',link('/control/boards/growth/',f))
    def test_status_allowlist(self):
        self.assertEqual(status_for('events','dead'),'dead');self.assertEqual(status_for('support','dead'),'')
        self.assertEqual(status_for('events','status__contains'),'')
    def test_date_bounds(self):
        now=datetime(2026,12,4,tzinfo=timezone.utc);qs=Mock();bounded=qs.filter.return_value
        period(qs,'created_at',parse({'window':'7'}),now)
        qs.filter.assert_called_once_with(created_at__lte=now);bounded.filter.assert_called_once_with(created_at__gte=now-timedelta(days=7))
        qs.reset_mock();period(qs,'created_at',parse({'window':'all'}),now);bounded.filter.assert_not_called()
