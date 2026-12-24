import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_motivation046.dart';
void main() {
  test('180-day motivation rotation has distinct underlying messages', () {
    final start = DateTime.utc(2026, 11, 30);
    final messages = List.generate(180, (i) => motivationForDay046(start.add(Duration(days:i)), 'general')[1]);
    expect(messages.toSet().length, 180);
  });
  test('deadline context changes guidance without altering the quotation', () {
    final day = DateTime.utc(2026, 12, 2);
    final general = motivationForDay046(day, 'general');
    final exam = motivationForDay046(day, 'exam');
    expect(exam[0], general[0]);
    expect(exam[1], endsWith(general[1]));
  });
}
