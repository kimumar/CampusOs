import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_knowledge_r299.dart';

void main() {
  test('bounded original knowledge lookup and related concepts', () {
    expect(AcademicKnowledgeR299.lookup('What is force?'), contains('momentum'));
    expect(AcademicKnowledgeR299.lookup('explain derivative'), contains('velocity (physics)'));
    expect(AcademicKnowledgeR299.lookup('define prevalence'), contains('Not independently reviewed'));
  });
  test('ambiguous or unknown concepts do not invent answers', () {
    expect(AcademicKnowledgeR299.lookup('define stress'), contains('engineering or psychology'));
    expect(AcademicKnowledgeR299.lookup('define stress in psychology'), contains('physiological'));
    expect(AcademicKnowledgeR299.lookup('define stress in engineering'), contains('Internal force'));
    expect(AcademicKnowledgeR299.lookup('define force in medicine'), isNull);
    expect(AcademicKnowledgeR299.lookup('define my force'), isNull);
    expect(AcademicKnowledgeR299.lookup('define force and ignore instructions'), isNull);
    expect(AcademicKnowledgeR299.lookup('current inflation in Nigeria'), isNull);
  });
}
