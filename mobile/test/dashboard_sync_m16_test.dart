import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/dashboard_sync_m16.dart';

void main() {
  test('one dashboard snapshot is fresh within its server-declared window', () {
    final now = DateTime.utc(2026, 12, 7, 10);
    final snapshot = {
      'schema_version': 1,
      'dashboard_contract': {
        'generated_at': now.toIso8601String(),
        'stale_after_seconds': 60,
      },
      'snapshot_sha256': List.filled(64, 'a').join(),
    };
    expect(DashboardSyncM16.snapshotIsFresh(snapshot, now: now), isTrue);
    expect(DashboardSyncM16.snapshotIsFresh(snapshot,
        now: now.add(const Duration(seconds: 61))), isFalse);
  });

  test('dashboard snapshot rejects missing, future or invalid freshness values', () {
    final now = DateTime.utc(2026, 12, 7, 10);
    expect(DashboardSyncM16.snapshotIsFresh({}, now: now), isFalse);
    expect(DashboardSyncM16.snapshotIsFresh({
      'dashboard_contract': {
        'generated_at': now.add(const Duration(minutes: 2)).toIso8601String(),
        'stale_after_seconds': 60,
      }
    }, now: now), isFalse);
    expect(DashboardSyncM16.snapshotIsFresh({
      'dashboard_contract': {
        'generated_at': now.toIso8601String(),
        'stale_after_seconds': 99999,
      }
    }, now: now), isFalse);
  });
}
