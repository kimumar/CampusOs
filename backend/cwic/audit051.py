"""Bounded read-only financial audit archive. No bank matching or statutory certification."""
import csv, hashlib, io, json, tempfile, zipfile
from django.contrib.admin.views.decorators import staff_member_required
from django.http import FileResponse,HttpResponseForbidden,JsonResponse
from django.views.decorators.http import require_GET
from django.utils import timezone
from .owner import export_rows,safe_cell
from .models import JournalLine
from django.db.models import Sum

@staff_member_required(login_url='/admin/login/')
@require_GET
def audit_package(request):
    if not request.user.is_superuser:return HttpResponseForbidden()
    from .snapshot055l import financial_snapshot
    with financial_snapshot() as consistent:
        return _build_audit(consistent)

def _build_audit(consistent):
    tmp=tempfile.TemporaryFile(mode='w+b')
    try:
        manifest={}; total_bytes=0
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as archive:
            for kind in ('payments','rewards','journal','settlements','settlement_payments','expenses','bank_statement','period_closes','payout_bank_matches','payout_bank_rewards','reversals','adjustments','bank_debit_reviews','provider_cases','bank_balance_proofs','bank_movements','expense_fx','payout_approvals','reversal_postings','settlement_deductions'):
                name=f'{kind}.csv'; digest=hashlib.sha256()
                with archive.open(name,'w') as out:
                    buf=io.StringIO(); writer=csv.writer(buf)
                    for row in export_rows(kind):
                        buf.seek(0);buf.truncate(0);writer.writerow([safe_cell(v) for v in row]);raw=buf.getvalue().encode('utf-8');out.write(raw);digest.update(raw)
                        total_bytes+=len(raw)
                        if total_bytes>100_000_000: raise ValueError('Export exceeds safe size')
                manifest[name]=digest.hexdigest()
            name='trial_balance.csv'; buf=io.StringIO(); writer=csv.writer(buf);writer.writerow(['account','debit_kobo','credit_kobo'])
            for r in JournalLine.objects.values('account').annotate(d=Sum('debit_kobo'),c=Sum('credit_kobo')).order_by('account'):
                writer.writerow([safe_cell(r['account']),r['d'],r['c']])
            raw=buf.getvalue().encode();archive.writestr(name,raw);manifest[name]=hashlib.sha256(raw).hexdigest()
            from .models import FinanceAttachment
            for f in FinanceAttachment.objects.order_by('pk').iterator(chunk_size=1):
                raw=bytes(f.content)
                if len(raw)!=f.size or hashlib.sha256(raw).hexdigest()!=f.sha256:raise ValueError('Evidence integrity mismatch')
                total_bytes+=len(raw)
                if total_bytes>100_000_000:raise ValueError('Export exceeds safe size')
                ext={'application/pdf':'pdf','image/png':'png','image/jpeg':'jpg'}[f.content_type]
                name=f'evidence/{f.sha256}.{ext}';archive.writestr(name,raw);manifest[name]=f.sha256
            raw=json.dumps({'generated_at':timezone.now().isoformat(),'consistent_database_snapshot':consistent,'scope':'Recorded ledger and source transactions; not independently audited. Completeness, taxes, reversals and external evidence require review.'},indent=2).encode();archive.writestr('README.json',raw);manifest['README.json']=hashlib.sha256(raw).hexdigest()
            archive.writestr('SHA256_MANIFEST.json',json.dumps(manifest,indent=2))
        tmp.seek(0)
        response=FileResponse(tmp,as_attachment=True,filename='CampusWalk_Source_Audit.zip');response['Cache-Control']='no-store';return response
    except ValueError:
        tmp.close();return JsonResponse({'detail':'Export exceeded safe capacity or evidence failed integrity validation; review the ledger and attachments.'},status=413)
    except BaseException:
        tmp.close();raise

from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect
@staff_member_required(login_url='/admin/login/')
@require_POST
@csrf_protect
def reconcile_finance(request):
    if not request.user.is_superuser:return HttpResponseForbidden()
    from .finance051 import reconcile
    return JsonResponse(reconcile(limit=500))
