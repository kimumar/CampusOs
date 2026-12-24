import 'academic_revision_cache_r98.dart';

class AccountScope {
  AccountScope._();
  static String? _id;
  static int _generation = 0;
  static bool get active => _id != null;
  static int get generation => _generation;
  static String get id {
    final value = _id;
    if (value == null || value.isEmpty) throw StateError('No authenticated account');
    return value;
  }
  static void activate(String id) {
    if (id.isEmpty || !RegExp(r'^[a-fA-F0-9-]{36}$').hasMatch(id)) {
      throw ArgumentError('Invalid account ID');
    }
    if (_id != id) { _generation++; AcademicRevisionCacheR98.clear(); }
    _id = id;
  }
  static void clear() {
    _generation++;
    _id = null;
    AcademicRevisionCacheR98.clear();
  }
  static String key(String recordId) => '$id::$recordId';
  static bool owns(Object? key) => key is String && key.startsWith('$id::');
}
