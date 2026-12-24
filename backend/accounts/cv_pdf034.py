"""Private CV PDF rendering; no disk writes, remote calls or invented credentials."""
from io import BytesIO
from xml.sax.saxutils import escape


def build_cv_pdf(content):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=48, rightMargin=48,
                            topMargin=42, bottomMargin=42, title='Curriculum Vitae', author='')
    name = ParagraphStyle('Name', fontName='Helvetica-Bold', fontSize=22, leading=26, textColor=colors.HexColor('#172D46'), spaceAfter=8)
    role = ParagraphStyle('Role', fontName='Helvetica', fontSize=13, leading=17, spaceAfter=15)
    heading = ParagraphStyle('Heading', fontName='Helvetica-Bold', fontSize=12, leading=16, spaceBefore=10, spaceAfter=5, keepWithNext=True, textColor=colors.HexColor('#172D46'))
    body = ParagraphStyle('Body', fontName='Helvetica', fontSize=10.5, leading=15, spaceAfter=5, splitLongWords=True)
    def p(value, style):
        # Strip non-printable controls, escape ReportLab markup, preserve line breaks.
        value = ''.join(c for c in str(value) if c.isprintable() or c in '\n\t')
        return Paragraph(escape(value).replace('\n','<br/>'), style)
    story = [p(content['name'], name), p(content['target_role'], role)]
    for title, value in [('Contact', content.get('contact','')), ('Education', '\n'.join(filter(None, [content.get('degree'), content.get('institution')]))), ('Skills', content.get('skills')), ('Projects', content.get('projects')), ('Experience', content.get('experience'))]:
        if value and value.strip():
            story.extend([p(title, heading), p(value, body)])
    def footer(canvas, document):
        canvas.setFont('Helvetica', 9)
        canvas.setFillColor(colors.HexColor('#526174'))
        canvas.drawRightString(A4[0]-48, 24, str(document.page))
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
