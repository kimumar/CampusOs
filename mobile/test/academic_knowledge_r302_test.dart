import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_knowledge_r301.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
void main(){
  final row=<String,dynamic>{'topic':'Économie','discipline':'Economics','summary':'Synthetic test material.','attribution':'Fixture','source_url':'https://en.wikipedia.org/wiki/Example','revision':'1','license':'CC-BY-SA-4.0','reviewed_at':'2026-12-13T00:00:00Z'};
  test('accented academic topic and conflicting records',(){expect(ReviewedKnowledgeR301.select('Define économie',[row]),contains('Synthetic'));expect(ReviewedKnowledgeR301.select('Define économie',[row,{...row,'summary':'Other'}]),contains('disagree'));});
  test('private lecture notes excluded from public query',(){expect(ReviewedKnowledgeR301.topic('Define économie from my lecture notes'),isNull);expect(LogicalRouteM50A.plan('Define économie from my lecture notes',null)?.single['kind'],'document');});
}
