import 'dart:async';

/// One running pass and at most one trailing pass. Every caller waits for a
/// pass that includes its request; newer sessions replace only pending work.
class AcademicRefreshQueueR95 {
  AcademicRefreshQueueR95(this.isCurrent, this.run);
  final bool Function(int) isCurrent;
  final Future<void> Function(int, bool) run;
  _RefreshBatch? _pending;
  bool _running = false;

  Future<void> request(int generation, bool syncCloud) {
    if (!isCurrent(generation)) return Future<void>.value();
    var batch = _pending;
    if (batch == null || batch.generation != generation) {
      batch?.done.complete();
      batch = _RefreshBatch(generation, syncCloud);
      _pending = batch;
    } else {
      batch.syncCloud = batch.syncCloud || syncCloud;
    }
    if (!_running) {
      _running = true;
      scheduleMicrotask(_drain);
    }
    return batch.done.future;
  }

  Future<void> _drain() async {
    try {
      while (_pending != null) {
        final batch = _pending!;
        _pending = null;
        try {
          if (isCurrent(batch.generation)) {
            await run(batch.generation, batch.syncCloud);
          }
          batch.done.complete();
        } catch (error, stack) {
          batch.done.completeError(error, stack);
        }
      }
    } finally {
      _running = false;
    }
  }
}

class _RefreshBatch {
  _RefreshBatch(this.generation, this.syncCloud);
  final int generation;
  bool syncCloud;
  final done = Completer<void>();
}
