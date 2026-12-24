import 'dart:math' as math;
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:file_picker/file_picker.dart';
import 'package:image_picker/image_picker.dart';

/// Shared native presentation bounds. A page never deletes or changes a record.
class AssistantPageM43C<T> {
  final List<T> items;
  final int page, pageCount;
  const AssistantPageM43C._(this.items, this.page, this.pageCount);
  static AssistantPageM43C<T> window<T>(List<T> records, int requested,
      {required int pageSize, bool newestFirst = false}) {
    if (pageSize < 1 || pageSize > 40) throw ArgumentError('Invalid page size');
    final count = math.max(1, (records.length + pageSize - 1) ~/ pageSize);
    final page = requested.clamp(0, count - 1).toInt();
    final end = newestFirst ? records.length - page * pageSize : math.min(records.length, (page + 1) * pageSize);
    final start = newestFirst ? math.max(0, end - pageSize) : page * pageSize;
    return AssistantPageM43C<T>._(records.sublist(start, end), page, count);
  }
}

class AssistantPlatformM43C {
  static const _device = MethodChannel('campuswalk/device054');
  /// iOS Documents is the existing Hive root. Exclude it from automatic backup
  /// before opening any records; never erase or relocate an existing store.
  static Future<void> protectLocalRecords() async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.iOS) return;
    final protected = await _device.invokeMethod<bool>('protectLocalRecords');
    if (protected != true) throw StateError('Local record protection unavailable.');
  }

  /// Some native pickers expose a cached path rather than a read stream.
  /// Never read the whole file eagerly; the existing image validator bounds it.
  static Stream<List<int>>? selectedImageStream(PlatformFile file) {
    final stream = file.readStream;
    if (stream != null) return stream;
    if (kIsWeb || file.path == null || file.path!.isEmpty) return null;
    return XFile(file.path!).openRead();
  }
}
