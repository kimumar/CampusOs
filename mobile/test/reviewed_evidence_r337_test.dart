import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_knowledge_r301.dart';
void main(){
 final r=<String,dynamic>{'topic':'Federalism','discipline':'Politics','summary':'Synthetic statement.','attribution':'Fixture A','source_url':'https://example.invalid/a','revision':'1','license':'CC-BY-4.0','provider':'wikipedia','reviewed_at':'2026-12-13','published_at':'2026-12-12','license_evidence_url':'https://example.invalid/license'};
 final b=<String,dynamic>{...r,'topic':'Dramatic irony','discipline':'Theatre Arts','attribution':'Fixture B','summary':'Synthetic theatre statement.'};
 const q='compare reviewed evidence for federalism in politics vs dramatic irony in theatre arts';
 test('both disciplines, license evidence and review limitations',(){final s=ReviewedKnowledgeR301.select(q,[r,b]);expect(s,contains('Fixture A'));expect(s,contains('Fixture B'));expect(s,contains('license evidence'));expect(s,contains('no verified synthesis'));});
 test('missing, conflict, provenance and privacy',(){expect(ReviewedKnowledgeR301.select(q,[r]),contains('No currently reviewed material'));expect(ReviewedKnowledgeR301.select('define federalism',[r,{...r,'revision':'2'}]),contains('revision 2'));expect(ReviewedKnowledgeR301.select('define federalism',[r,{...r,'summary':'SYNTHETIC STATEMENT.'}]),contains('disagree'));expect(ReviewedKnowledgeR301.evidenceQuery('reviewed evidence for my notes'),isNull);});
 test('bounded output',(){expect(ReviewedKnowledgeR301.select(q,[{...r,'summary':List.filled(1900,'x').join()},{...b,'summary':List.filled(1900,'y').join()}]),contains('no partial source was shown'));});
}
