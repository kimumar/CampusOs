import tempfile
import unittest
from pathlib import Path
from scripts.dart_source_audit_r91 import LexicalAudit, audit

class LexicalTests(unittest.TestCase):
    def test_strings_nested_comments_and_interpolation(self):
        text = '''/* [ /* ) */ ] */ final a = "${foo({'x': '}'})}"; final b = r'${[(}'; // }\nfinal c = """{\ntext""";'''
        self.assertEqual(LexicalAudit(text).run(), [])
    def test_delimiter_and_interpolation_failures(self):
        for source in ('void f(){ [); }', 'final s="${foo(1}";', 'final a="oops\n', '/* open'):
            with self.subTest(source=source):self.assertTrue(LexicalAudit(source).run())
    def test_directives_in_comments_ignored_and_conditional_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'lib').mkdir();(root/'pubspec.lock').write_text('packages:\n  flutter:\n    version: 1\n')
            (root/'lib/a.dart').write_text("// import 'missing.dart';\nexport 'b.dart' if (dart.library.io) 'c.dart';\nimport 'package:unknown/foo.dart';\n")
            (root/'lib/b.dart').write_text('void f() {}')
            result=audit(root);self.assertEqual(result['directive_references'],3);self.assertEqual(len(result['issues']),2)
            self.assertTrue(any('c.dart' in x['message'] for x in result['issues']))
            self.assertTrue(any('unknown' in x['message'] for x in result['issues']))
    def test_missing_directive_semicolon(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'pubspec.lock').write_text('packages:\n');(root/'a.dart').write_text("import 'dart:core'\nvoid f() {}")
            self.assertTrue(any('terminator' in x['message'] for x in audit(root)['issues']))
    def test_ci_real_parser_analysis_and_tests(self):
        workflow=(Path(__file__).resolve().parents[1]/'.github/workflows/campuswalk-ci.yml').read_text()
        for command in ('flutter pub get --enforce-lockfile','dart format --output=none lib test','flutter analyze --no-pub','flutter test --no-pub'):
            self.assertIn(command,workflow)
        self.assertIn("android-debug:\n    needs: flutter",workflow)
