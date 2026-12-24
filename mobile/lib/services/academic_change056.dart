import 'package:flutter/foundation.dart';
import 'auth_api.dart';
import 'study_mission_storage.dart';
import 'academic_notifications.dart';
import 'cloud_sync.dart';
import 'academic_refresh_queue_r95.dart';
import 'academic_horizon_r103.dart';

/// Call after an authoritative local write, not before. No record content is
/// transmitted here. A bounded trailing refresh incorporates intervening writes.
class AcademicChange056 {
  static bool _current(int generation) =>
      generation == AuthApi.sessionGeneration && AuthApi.account != null;
  static final _queue = AcademicRefreshQueueR95(_current, _refresh);

  static Future<void> refresh({required int generation, bool syncCloud = true}) =>
      _queue.request(generation, syncCloud);

  static Future<void> _refresh(int generation, bool syncCloud) async {
    if (!_current(generation)) return;
    try {
      await StudyMissionStorage.initialize();
      if(!_current(generation))return;
      await StudyMissionStorage.ensureToday();
    } catch (_) { debugPrint('Academic mission refresh pending'); }
    if (!_current(generation)) return;
    try { await AcademicHorizonR103.request(generation); }
    catch (_) { debugPrint('Saved outlook refresh pending'); }
    if (!_current(generation)) return;
    try { await AcademicNotifications.reschedule(); }
    catch (_) { debugPrint('Academic reminder refresh pending'); }
    if (_current(generation) && syncCloud) CloudSync.queueSync();
  }
}
