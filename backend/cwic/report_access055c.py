from datetime import datetime
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden,JsonResponse,HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET
from django.utils import timezone
from .models import FinancialReportGrant
from .finance054 import statements
from .system_rules055c import period_ok,grant_allows
import csv,io

@login_required(login_url="/join/login/")
@require_GET
def report_access(request):
    user=request.user;now=timezone.now()
    if not user.is_active or not user.email_verified:return HttpResponseForbidden()
    grant=None if user.is_superuser else FinancialReportGrant.objects.filter(user=user,active=True,starts_at__lte=now,expires_at__gt=now).first()
    if not user.is_superuser and not grant:return HttpResponseForbidden()
    if not request.GET.get('start') and not request.GET.get('end'):
        response=render(request,'cwic/reports055c.html',{'grant':grant});response['Cache-Control']='private, no-store';return response
    try:
        start=datetime.fromisoformat(request.GET['start'].replace('Z','+00:00'));end=datetime.fromisoformat(request.GET['end'].replace('Z','+00:00'))
        if not period_ok(start,end,now):raise ValueError()
        if grant and not grant_allows(start,end,now,grant.starts_at,grant.expires_at,grant.period_start,grant.period_end):return HttpResponseForbidden()
    except (ValueError,KeyError,TypeError):return JsonResponse({'detail':'Supply a historical UTC-offset period, maximum 366 days'},status=400)
    report=statements(start,end)
    # Closing balances include prior activity. A limited auditor sees only period movements, not earlier balances.
    rows=[('Period start',start.isoformat()),('Period end (exclusive)',end.isoformat())]
    for name,value in sorted(report['period']['balances_kobo'].items()):rows.append(('Period net debit less credit: '+name,value))
    for key in ('revenue_kobo','expenses_kobo','surplus_kobo','debit_kobo','credit_kobo','balanced','unclassified_accounts'):
        rows.append((key,str(report['period'][key])))
    rows.extend(('Cash flow: '+key,value) for key,value in report['cash_flow'].items())
    if user.is_superuser:
        rows.extend((key,str(value)) for key,value in report['balance_sheet'].items())
    rows.append(('Scope','Recorded ledger only; incomplete and not independently audited. Amounts are kobo.'))
    kind=request.GET.get('format','csv')
    if kind=='csv':
        from .owner import safe_cell
        out=io.StringIO();writer=csv.writer(out);writer.writerow(['Metric','Value']);writer.writerows([[safe_cell(x),safe_cell(y) if not isinstance(y,int) else y] for x,y in rows]);response=HttpResponse(out.getvalue(),content_type='text/csv; charset=utf-8');filename='financial-period.csv'
    elif kind=='xlsx':
        from openpyxl import Workbook
        from openpyxl.styles import Font
        out=io.BytesIO();book=Workbook();sheet=book.active;sheet.title='Recorded period';sheet.append(['Metric','Value'])
        for a,b in rows:
            sheet.append([str(a),b if type(b) in (int,bool) else str(b)])
            for cell in sheet[sheet.max_row]:
                if cell.data_type=='f':cell.data_type='s'
        for cell in sheet[1]:cell.font=Font(bold=True)
        sheet.column_dimensions['A'].width=65;sheet.column_dimensions['B'].width=50;sheet.freeze_panes='A2';book.save(out)
        response=HttpResponse(out.getvalue(),content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');filename='financial-period.xlsx'
    elif kind=='pdf':
        from reportlab.platypus import SimpleDocTemplate,Table,TableStyle,Paragraph,Spacer
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib import colors
        from xml.sax.saxutils import escape
        out=io.BytesIO();styles=getSampleStyleSheet();normal=styles['BodyText'];data=[[Paragraph(escape(str(x)),normal),Paragraph(escape(str(y)),normal)] for x,y in [('Metric','Value')]+rows];table=Table(data,colWidths=[260,210],repeatRows=1);table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e4e9ef')),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,0),1,colors.grey)]));SimpleDocTemplate(out).build([Paragraph('Campus Walk | Recorded financial report',styles['Title']),Spacer(1,12),table]);response=HttpResponse(out.getvalue(),content_type='application/pdf');filename='financial-period.pdf'
    else:return JsonResponse({'detail':'Unsupported format'},status=400)
    response['Content-Disposition']=f'attachment; filename="{filename}"';response['Cache-Control']='private, no-store';response['X-Content-Type-Options']='nosniff';return response
