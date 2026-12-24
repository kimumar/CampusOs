import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_knowledge_r301.dart';
void main(){
  final row=<String,dynamic>{'topic':'Federalism','discipline':'Civics','summary':'Synthetic test material.','attribution':'Fixture','source_url':'https://en.wikipedia.org/wiki/Example','revision':'1','license':'CC-BY-SA-4.0','reviewed_at':'2026-12-13T00:00:00Z'};
  test('exact public knowledge and attribution',(){expect(ReviewedKnowledgeR301.select('define federalism in civics',[row]),contains('CC-BY-SA-4.0'));expect(ReviewedKnowledgeR301.select('define other',[row]),isNull);});
  test('conflicts and discipline ambiguity are not asserted as truth',(){expect(ReviewedKnowledgeR301.select('define federalism',[row,{...row,'summary':'Other'}]),contains('disagree'));expect(ReviewedKnowledgeR301.select('define federalism',[row,{...row,'discipline':'History'}]),contains('ambiguous'));});
}
