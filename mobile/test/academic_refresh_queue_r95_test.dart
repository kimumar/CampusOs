import 'dart:async';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_refresh_queue_r95.dart';

void main() {
  test('burst coalesces, trailing edits run after current pass', () async {
    final entered = Completer<void>();
    final resume = Completer<void>();
    final calls = <bool>[];
    final queue = AcademicRefreshQueueR95((g) => g == 1, (g, cloud) async {
      calls.add(cloud);
      if (calls.length == 1) { entered.complete(); await resume.future; }
    });
    final first = queue.request(1, false);
    await entered.future;
    final pending = List.generate(30, (i) => queue.request(1, i == 20));
    expect(calls, [false]);
    resume.complete();
    await Future.wait([first, ...pending]);
    expect(calls, [false, true]);
  });
  test('stale session pending work cannot run in a new account', () async {
    var generation = 1;
    final entered = Completer<void>();
    final resume = Completer<void>();
    final calls = <int>[];
    final queue = AcademicRefreshQueueR95((g) => g == generation, (g, cloud) async {
      calls.add(g);
      if (g == 1) { entered.complete(); await resume.future; }
    });
    final first = queue.request(1, true);
    await entered.future;
    final stale = queue.request(1, true);
    generation = 2;
    final next = queue.request(2, false);
    resume.complete();
    await Future.wait([first, stale, next]);
    expect(calls, [1, 2]);
  });
}
