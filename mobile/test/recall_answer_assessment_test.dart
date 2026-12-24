import 'package:flutter_test/flutter_test.dart';
// ignore: avoid_relative_lib_imports
import 'package:campusos_mobile/services/recall_answer_assessment.dart';

void main() {
  test('normalizes case, punctuation, and repeated whitespace', () {
    expect(
      RecallAnswerAssessment.normalize('  Chemical,   ENERGY! '),
      'chemical energy',
    );
  });

  test('accepts an explicitly listed alternative answer', () {
    expect(
      RecallAnswerAssessment.matchesAcceptedAnswer(
        'CHEMICAL energy.',
        ['chemical energy', 'stored energy'],
      ),
      isTrue,
    );
  });

  test('does not treat an unlisted paraphrase as an exact fill-blank match', () {
    expect(
      RecallAnswerAssessment.matchesAcceptedAnswer(
        'energy stored in chemical bonds',
        ['chemical energy'],
      ),
      isFalse,
    );
  });

  test('preserves mathematical signs, fractions, decimals and case', () {
    for (final pair in [['-5','5'],['1/2','1-2'],['1.2','12'],['x=2','X=2'],['2+3','2-3']]) {
      expect(RecallAnswerAssessment.matchesAcceptedAnswer(pair[0],[pair[1]]),isFalse);
    }
    expect(RecallAnswerAssessment.matchesAcceptedAnswer('−5',['-5']),isTrue);
  });

  test('does not match an empty response', () {
    expect(
      RecallAnswerAssessment.matchesAcceptedAnswer('   ', ['photosynthesis']),
      isFalse,
    );
  });
}
