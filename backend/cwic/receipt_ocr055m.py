"""Local-only receipt image text extraction; never posts a transaction."""
import io,os,subprocess,tempfile,warnings
from pathlib import Path
from .finance_rules055m import receipt_candidates
from .bounded_process_r124 import capture


def extract_image(raw,executable):
    from PIL import Image
    if not isinstance(raw,bytes) or not 0<len(raw)<=1048576:raise ValueError('Receipt exceeds evidence size limit')
    path=Path(executable)
    if not path.is_absolute() or not path.is_file():raise ValueError('Configure absolute Tesseract executable path')
    with warnings.catch_warnings():
        warnings.simplefilter('error',Image.DecompressionBombWarning)
        try:
            with Image.open(io.BytesIO(raw)) as im:
                if im.format not in ('PNG','JPEG') or im.width*im.height>8_000_000 or getattr(im,'n_frames',1)!=1:raise ValueError('Single bounded PNG/JPEG required')
                im.load()
                with tempfile.TemporaryDirectory(prefix='cw_receipt_') as temp:
                    src=Path(temp)/'receipt.png'
                    im.convert('L').save(src)
                    env={k:v for k,v in os.environ.items() if k.upper() in {'PATH','SYSTEMROOT','WINDIR','TEMP','TMP','TESSDATA_PREFIX','LANG','LC_ALL'}}
                    data=capture([str(path),str(src),'stdout','-l','eng','--psm','6'],cwd=temp,env=env,cap=100000)
                    if len(data)>100000:raise ValueError('OCR output exceeds safe size')
        except (OSError,Image.DecompressionBombError,Image.DecompressionBombWarning,subprocess.SubprocessError) as exc:raise ValueError('Receipt could not be processed safely') from exc
    text=data.decode('utf-8',errors='replace')[:50000]
    return {'text':text,'candidate_totals_kobo':receipt_candidates(text),'review_required':True,'posted':False}


def extract_pdf(raw,executable):
    """Local text-layer extraction only; bounded first ten pages, no automatic posting."""
    if not isinstance(raw,bytes) or not 0<len(raw)<=1048576 or not raw.startswith(b'%PDF-'):raise ValueError('Bounded PDF evidence required')
    path=Path(executable)
    if not path.is_absolute() or not path.is_file():raise ValueError('Configure an absolute pdftotext executable path')
    with tempfile.TemporaryDirectory(prefix='cw_invoice_') as temp:
        src=Path(temp)/'invoice.pdf';src.write_bytes(raw)
        env={k:v for k,v in os.environ.items() if k.upper() in {'PATH','SYSTEMROOT','WINDIR','TEMP','TMP','LANG','LC_ALL'}}
        try:
            data=capture([str(path),'-f','1','-l','10','-layout','-enc','UTF-8',str(src),'-'],cwd=temp,env=env,cap=100000)
            if len(data)>100000:raise ValueError('PDF text exceeds safe preview size')
        except (OSError,subprocess.SubprocessError) as exc:raise ValueError('PDF could not be processed safely') from exc
    text=data.decode('utf-8',errors='replace')[:50000]
    return {'text':text,'candidate_totals_kobo':receipt_candidates(text),'review_required':True,'posted':False,'scope':'First ten pages, embedded text only; scanned or incomplete invoices require manual review.'}


def preview(actor,digest):
    if not actor.is_active or not actor.is_superuser:raise PermissionError('Owner required')
    from django.conf import settings
    from .models import FinanceAttachment
    from .finance055k import source_evidence
    source_evidence(digest)
    row=FinanceAttachment.objects.get(sha256=digest)
    if row.content_type=='application/pdf':return extract_pdf(bytes(row.content),getattr(settings,'CW_RECEIPT_PDFTOTEXT',''))|{'evidence_sha256':digest}
    if row.content_type not in ('image/png','image/jpeg'):raise ValueError('Supported image or PDF receipt required')
    return extract_image(bytes(row.content),getattr(settings,'CW_RECEIPT_TESSERACT',''))|{'evidence_sha256':digest}
