import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_knowledge_r301.dart';
void main(){
 final p=<String,dynamic>{'topic':'Federalism','discipline':'Politics','summary':'Synthetic political perspective.','attribution':'Fixture P','source_url':'https://example.invalid/p','revision':'1','license':'CC-BY-4.0','reviewed_at':'2026-12-01'};
 final e=<String,dynamic>{...p,'discipline':'Economics','summary':'Synthetic economic perspective.','attribution':'Fixture E'};
 const q='Compare federalism in politics vs economics';
 final prior=<String,dynamic>{'question':'Define federalism in politics','answer':'1. Reviewed public study material (not independent proof):\nSynthetic political perspective.','generated':false,'premium':false};
 test('both attributed perspectives; missing or conflicting material is explicit',(){final a=ReviewedKnowledgeR301.select(q,[p,e]);expect(a,contains('Fixture P'));expect(a,contains('Fixture E'));expect(a,contains('not a verified synthesis'));expect(ReviewedKnowledgeR301.select(q,[p]),contains('No currently reviewed material'));expect(ReviewedKnowledgeR301.select(q,[p,e,{...e,'summary':'Disputed'}]),contains('disagree'));});
 test('follow-up reselects current material and refuses nonpublic history',(){expect(ReviewedKnowledgeR301.select('What about in economics?',[e],previous:prior),contains('Fixture E'));expect(ReviewedKnowledgeR301.select('What about in economics?',[p],previous:prior),isNull);expect(ReviewedKnowledgeR301.select('What about in economics?',[e],previous:{...prior,'generated':true}),isNull);expect(ReviewedKnowledgeR301.select('What about in economics?',[e],previous:{...prior,'question':'Define federalism from my notes'}),isNull);});
 test('same discipline and private query refused',(){expect(ReviewedKnowledgeR301.query('Compare federalism in politics vs politics',null),isNull);expect(ReviewedKnowledgeR301.query('Compare federalism in my notes vs economics',null),isNull);});
}
