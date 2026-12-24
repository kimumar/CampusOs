import unittest, shutil, io
from .curriculum_pdf056 import canonical_text,canonical_pdf
from .registry_rules055n import reviewed_rows
HEADER='Department Code  Department Name  Faculty  Course Code  Title  Session'
ROW='eng  Engineering  Engineering  ENG101  Applied Mechanics  2026/27'
class PdfCurriculumTests(unittest.TestCase):
    def test_explicit_table(self):
        raw=canonical_text(HEADER+'\n'+ROW+'\f','uni','University')
        self.assertEqual(reviewed_rows(raw)[1],[('eng','Engineering','Engineering','ENG101','Applied Mechanics','2026/27')])
    def test_reject_incomplete_or_ambiguous(self):
        for text in ('',HEADER,HEADER+'\n'+ROW+'\nextra',HEADER+'\n'+ROW+'\f\f', (HEADER+'\n'+ROW+'\f')*11,(HEADER+'\n'+ROW+'\f')*2):
            with self.assertRaises(ValueError):canonical_text(text,'uni','University')
    @unittest.skipUnless(shutil.which('pdftotext'),'local extraction executable unavailable')
    def test_actual_synthetic_pdf(self):
        from reportlab.pdfgen import canvas
        stream=io.BytesIO();pdf=canvas.Canvas(stream,pagesize=(1000,300));pdf.setFont('Courier',10)
        for i,fields in enumerate((HEADER.split('  '),ROW.split('  '))):
            for x,field in zip((20,140,320,490,620,850),fields):pdf.drawString(x,250-i*20,field)
        pdf.save()
        self.assertEqual(len(reviewed_rows(canonical_pdf(stream.getvalue(),'uni','University',shutil.which('pdftotext')))[1]),1)
