"""The migration preservation exception is exact, prospective and narrowly scoped."""
import sqlite3, tempfile, unittest
from pathlib import Path
from contextlib import closing
from rehearse_m01_migration import snapshot

class PriceProjectionR30(unittest.TestCase):
    def test_only_approved_singleton_price_can_change(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'fixture.sqlite3'
            with closing(sqlite3.connect(db)) as c:
                c.executescript('CREATE TABLE accounts_campusbusinesssettings (id INTEGER PRIMARY KEY, monthly_intro_price_ngn INTEGER, monthly_price_ngn INTEGER, monthly_sales_enabled INTEGER); INSERT INTO accounts_campusbusinesssettings VALUES(1,300,1000,0); CREATE TABLE payments (id INTEGER PRIMARY KEY, amount INTEGER); INSERT INTO payments VALUES(1,1000);');c.commit()
                before=snapshot(db);expected=snapshot(db,approved_m09_price=True)
                self.assertNotEqual(before,expected)
                c.execute('UPDATE accounts_campusbusinesssettings SET monthly_price_ngn=700 WHERE id=1');c.commit()
                self.assertEqual(snapshot(db,before,allow_added=True),expected)
                c.execute('UPDATE payments SET amount=700');c.commit()
                self.assertNotEqual(snapshot(db,before,allow_added=True),expected)
                c.execute('UPDATE payments SET amount=1000');c.execute('UPDATE accounts_campusbusinesssettings SET monthly_sales_enabled=1');c.commit()
                self.assertNotEqual(snapshot(db,before,allow_added=True),expected)
                c.execute('UPDATE accounts_campusbusinesssettings SET monthly_price_ngn=800');c.commit()
                with self.assertRaises(ValueError):snapshot(db,approved_m09_price=True)
    def test_missing_singleton_not_created(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'fixture.sqlite3'
            with closing(sqlite3.connect(db)) as c:
                c.execute('CREATE TABLE accounts_campusbusinesssettings (id INTEGER PRIMARY KEY, monthly_intro_price_ngn INTEGER, monthly_price_ngn INTEGER)');c.commit()
                self.assertEqual(snapshot(db),snapshot(db,approved_m09_price=True))
