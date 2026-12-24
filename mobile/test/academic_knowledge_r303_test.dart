import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_knowledge_r301.dart';
void main(){
  test('expanded signed envelope remains bounded',(){
    expect(ReviewedKnowledgeR301.maxCacheEnvelopeBytes,1600000);
    expect(ReviewedKnowledgeR301.maxSetBytes,768000);
    expect(ReviewedKnowledgeR301.maxBytes,128000);
  });
}
