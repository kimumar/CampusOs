import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/daily_insights056.dart';

void main() {
  test('three-hour waking slots and no repeats in first twenty days', () {
    final start = DateTime(2026, 12, 4);
    final titles = <String>{};
    for (var d = 0; d < 20; d++) {
      for (final hour in dailyInsightHours056) {
        final item = insightForSlot056(DateTime(start.year, start.month, start.day+d), hour);
        expect(titles.add(item[0]), isTrue);
        if (hour == 9) expect(item[0], startsWith('Logic ·'));
        if (hour == 15) expect(item[0].startsWith('Philosophy ·') || item[0].startsWith('Logic ·'), isTrue);
        expect(item[1].length, lessThanOrEqualTo(180));
      }
    }
    expect(dailyInsightHours056, [9,12,15,18,21]);
  });
  test('invalid or expired news rejected', () {
    expect(currentAffairs056({}, DateTime.now()), isNull);
  });
}
