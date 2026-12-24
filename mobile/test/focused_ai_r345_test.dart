import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_knowledge_r299.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
void main(){
 test('natural questions and exact articles',(){expect(AcademicKnowledgeR299.lookup('What is meant by an algorithm?'),contains('procedure'));expect(AcademicKnowledgeR299.lookup('Help me understand the derivative'),contains('limit'));expect(AcademicKnowledgeR299.lookup('Could you explain stress?'),contains('Which discipline'));});
 test('stored depth preference changes only supported local definitions',(){expect(AcademicKnowledgeR299.preferenceRequest('prefer brief explanations'),'brief');expect(AcademicKnowledgeR299.preferredLookup('define force','brief'),isNot(contains('Related concepts:')));expect(AcademicKnowledgeR299.preferredLookup('define force','default'),contains('Related concepts:'));expect(AcademicKnowledgeR299.preferredLookup('define formative assessment','detailed'),contains('Illustrative application'));});
 test('natural local document summary and question routes',(){for(final q in ['summarise federalism from my notes','What do my notes say about federalism?']){expect(LogicalRouteM50A.documentSummaryRequest(q),isTrue);expect(LogicalRouteM50A.resolve(q,null)!.single['kind'],'document');}expect(LogicalRouteM50A.resolve('summarise my notes',null),isNull);});
}
