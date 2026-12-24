"""Portable regression for R78; ORM/Play device acceptance is separate."""
import sys,struct,unittest,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.zero_clearing_rules_r77 import verify
from accounts.netted_rules_r73 import review_link
from release_android_m08 import strict_object
from play_bundle_r77 import elf64_aligned
from accounts.financial_evidence_rules_r37 import exact_fee_allocations
class R78(unittest.TestCase):
    def test_mixed_zero(self):
        rows=[{'reference':'commercial','gross_kobo':700,'fee_kobo':7},{'reference':'subscription','gross_kobo':300,'fee_kobo':3}]
        s={'id':81,'gross':1000,'fee':10,'net':0,'deducted':990,'transactions':{'commercial':700,'subscription':300}}
        links=[review_link('refund',12,81,690),review_link('dispute',13,81,300)]
        self.assertTrue(verify(s,rows,links))
        self.assertEqual(exact_fee_allocations(300,3,297,[(1,300,3)]),{1:297})
        for invalid in (rows[:1],rows+rows[:1],[{**rows[0],'fee_kobo':8},rows[1]]):
            with self.assertRaises(ValueError):verify(s,invalid,links)
        with self.assertRaises(ValueError):verify(s,rows,links[:1])
    def test_duplicate_defines(self):
        with self.assertRaises(ValueError):json.loads('{"CW_GOOGLE_LIVE_BILLING":false,"CW_GOOGLE_LIVE_BILLING":true}',object_pairs_hook=strict_object)
    def test_elf_machine_and_congruence(self):
        d=bytearray(120);d[:7]=b'\x7fELF\x02\x01\x01';struct.pack_into('<H',d,18,183);struct.pack_into('<Q',d,32,64);struct.pack_into('<HH',d,54,56,1);struct.pack_into('<IIQQQQQQ',d,64,1,5,0,0,0,120,120,32768)
        self.assertTrue(elf64_aligned(d,abi='arm64-v8a'))
        with self.assertRaises(ValueError):elf64_aligned(d,abi='x86_64')
        struct.pack_into('<Q',d,80,16384)
        with self.assertRaises(ValueError):elf64_aligned(d,abi='arm64-v8a')
    def test_source_contract(self):
        read=lambda p:(ROOT/p).read_text()
        s=read('backend/cwic/provider_cases055l.py').split('def confirm_case(',1)[1]
        self.assertLess(s.index('CampusBusinessSettings.objects.select_for_update()'),s.index('ProviderCase055l.objects.select_for_update()'))
        self.assertIn('provider_clearing_batch=batch',read('backend/accounts/mixed_paystack_r72.py'))
        self.assertIn('Provider offset is not independently matched bank cash',read('backend/accounts/mixed_paystack_r72.py'))
        self.assertIn('cwic_settlement_source_xor_r78',read('backend/cwic/migrations/0049_subscription_nonbank_clearing_r78.py'))
        self.assertIn('occurred_at=occurred_at',read('backend/accounts/settlement_exception_r73.py'))
