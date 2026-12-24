from datetime import timedelta
from django.test import TestCase,override_settings
from django.utils import timezone
from django.contrib.auth import get_user_model
from .models import FinanceAttachment,BankStatementLine,JournalLine,FinanceClose
from .accounting055m import record_bank_movement
from .assets056 import register,post_depreciation,summary
import hashlib

@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=True,CW_OWNER_MFA_REQUIRED=False)
class Asset056Tests(TestCase):
    def test_reviewed_asset_and_replay(self):
        owner=get_user_model().objects.create_superuser(email='assets056@example.test',password='synthetic')
        date=timezone.now()-timedelta(days=20);raw=b'%PDF-synthetic-asset';digest=hashlib.sha256(raw).hexdigest()
        FinanceAttachment.objects.create(sha256=digest,content=raw,content_type='application/pdf',size=len(raw),uploaded_by=owner)
        line=BankStatementLine.objects.create(fingerprint=hashlib.sha256(b'asset').hexdigest(),bank_reference='asset',signed_kobo=-1001,occurred_at=date,imported_by=owner)
        movement=record_bank_movement(actor=owner,statement_id=line.pk,kind='equipment_purchase',evidence=digest)
        args=dict(actor=owner,movement_id=movement.pk,label='Synthetic equipment',residual=100,life_days=10,available_at=date,evidence=digest)
        asset=register(**args);self.assertEqual(register(**args).pk,asset.pk)
        with self.assertRaises(ValueError):register(**(args|{'residual':200}))
        post=dict(actor=owner,asset_id=asset.pk,evidence=digest)
        a=post_depreciation(**post,cutoff=date+timedelta(days=5));self.assertEqual(a.amount_kobo,450)
        self.assertEqual(post_depreciation(**post,cutoff=a.cutoff).pk,a.pk)
        b=post_depreciation(**post,cutoff=date+timedelta(days=10));self.assertEqual(b.amount_kobo,451)
        self.assertEqual(summary()['carrying_kobo'],100)
        self.assertEqual(JournalLine.objects.filter(account='equipment_cost').count(),1)
        self.assertIsNone(post_depreciation(**post,cutoff=date+timedelta(days=11)))
        with self.assertRaises(ValueError):post_depreciation(**post,cutoff=date+timedelta(days=4))

    def test_disposal_links_existing_bank_receipt(self):
        from .assets056 import dispose
        owner=get_user_model().objects.create_superuser(email='disposal056@example.test',password='synthetic')
        date=timezone.now()-timedelta(days=20);raw=b'%PDF-synthetic-disposal';digest=hashlib.sha256(raw).hexdigest()
        FinanceAttachment.objects.create(sha256=digest,content=raw,content_type='application/pdf',size=len(raw),uploaded_by=owner)
        line=BankStatementLine.objects.create(fingerprint=hashlib.sha256(b'purchase').hexdigest(),bank_reference='purchase',signed_kobo=-1000,occurred_at=date,imported_by=owner)
        movement=record_bank_movement(actor=owner,statement_id=line.pk,kind='equipment_purchase',evidence=digest)
        asset=register(actor=owner,movement_id=movement.pk,label='Equipment',residual=0,life_days=10,available_at=date,evidence=digest)
        disposed=date+timedelta(days=5)
        receipt=BankStatementLine.objects.create(fingerprint=hashlib.sha256(b'sale').hexdigest(),bank_reference='sale',signed_kobo=600,occurred_at=disposed,imported_by=owner)
        args=dict(actor=owner,asset_id=asset.pk,disposed_at=disposed,evidence=digest,statement_id=receipt.pk)
        row=dispose(**args);self.assertEqual(dispose(**args).pk,row.pk)
        self.assertEqual(row.depreciation_kobo,500);self.assertEqual(summary()['carrying_kobo'],0)
        self.assertEqual(row.bank_movement.statement_id,receipt.pk)
        with self.assertRaises(ValueError):post_depreciation(actor=owner,asset_id=asset.pk,cutoff=disposed+timedelta(days=1),evidence=digest)
