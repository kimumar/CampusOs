import 'cloud_sync.dart';
import 'account_scope.dart';
import 'dart:typed_data';
import 'package:hive_ce_flutter/hive_flutter.dart';

class StudentProfile {
  const StudentProfile({this.name = '', this.institutionType = '', this.institution = '', this.department = '', this.level = '', this.photo});
  final String name;
  final String institutionType;
  final String institution;
  final String department;
  final String level;
  final Uint8List? photo;
  bool get complete => institution.trim().isNotEmpty && department.trim().isNotEmpty && level.trim().isNotEmpty;
}

class ProfileStorage {
  ProfileStorage._();
  static Box<dynamic>? _box;
  static Future<void> initialize() async {
    _box = await Hive.openBox<dynamic>('campus_profile_v1');
  }
  static Box<dynamic> get _db {
    final box = _box;
    if (box == null || !box.isOpen) throw StateError('Profile storage is not initialized');
    return box;
  }
  static StudentProfile load() {
    final raw = _db.get(AccountScope.key('student'));
    if (raw is! Map) return const StudentProfile();
    final photo = raw['photo'];
    return StudentProfile(
      name: (raw['name'] ?? '').toString(),
      institutionType: (raw['institutionType'] ?? '').toString(),
      institution: (raw['institution'] ?? '').toString(),
      department: (raw['department'] ?? '').toString(),
      level: (raw['level'] ?? '').toString(),
      photo: photo is Uint8List ? photo : photo is List ? Uint8List.fromList(photo.cast<int>()) : null,
    );
  }
  // Device-local aggregate acknowledgement only; never exported with academic
  // backups. Scope it to the account and cap the rolling window.
  static Map<String, dynamic> progressAckR95(String owner) {
    if (AccountScope.id != owner) throw StateError('Account changed');
    final raw = _db.get('$owner::progress_ack_r95');
    return raw is Map && raw.length <= 36 ? Map<String, dynamic>.from(raw) : {};
  }
  static Future<void> saveProgressAckR95(String owner, Map<String, dynamic> value) async {
    if (AccountScope.id != owner || value.length > 36) throw StateError('Invalid progress scope');
    await _db.put('$owner::progress_ack_r95', value);
  }
  // A device/account-scoped opt-in revision. Zero (including legacy installs)
  // means off; odd revisions are enabled. Never export this preference.
  static int progressSyncConsentR215(String owner) {
    if (!AccountScope.active || AccountScope.id != owner) throw StateError('Account changed');
    final raw = _db.get('$owner::progress_sync_consent_r215');
    return raw is int && raw >= 0 ? raw : 0;
  }
  static Future<void> setProgressSyncConsentR215(String owner, bool enabled) async {
    final generation=AccountScope.generation;
    final previous=progressSyncConsentR215(owner);
    if(previous.isOdd==enabled)return;
    await _db.put('$owner::progress_sync_consent_r215',previous+1);
    await _db.flush();
    if(!AccountScope.active||AccountScope.id!=owner||AccountScope.generation!=generation)throw StateError('Account changed');
  }
  static Map<String,dynamic> progressDeltaStateR96(String owner) {
    if (AccountScope.id != owner) throw StateError('Account changed');
    final raw = _db.get('$owner::progress_delta_r96');
    return raw is Map ? Map<String,dynamic>.from(raw) : {};
  }
  static Future<void> saveProgressDeltaStateR96(String owner,Map<String,dynamic> value) async {
    if (AccountScope.id != owner) throw StateError('Account changed');
    await _db.put('$owner::progress_delta_r96',value);
  }
  static String? profileBaseR96(String owner) {
    if (AccountScope.id != owner) throw StateError('Account changed');
    final raw = _db.get('$owner::profile_base_r96');
    return raw is String && raw.length == 64 ? raw : null;
  }
  static Future<void> saveProfileBaseR96(String owner,String token) async {
    if (AccountScope.id != owner || token.length != 64) throw StateError('Invalid profile revision');
    await _db.put('$owner::profile_base_r96',token);
  }
  static bool get cloudPending => _db.get(AccountScope.key('profile_cloud_pending'), defaultValue: false) == true;
  static int _revision = 0;
  static int _writes = 0;
  static bool get writing => _writes > 0;
  static int get revision => _revision;
  static Future<void> markCloudSynced({required String owner, required int revision}) async {
    if (AccountScope.id != owner || revision != _revision || writing) return;
    await _db.put('$owner::profile_cloud_pending', false);
  }
  static Future<void> save(StudentProfile profile, {bool fromCloud = false}) async {
    final owner = AccountScope.id;
    _revision++; _writes++;
    try {
      await _db.put('$owner::student', {
        'name': profile.name, 'institutionType': profile.institutionType, 'institution': profile.institution,
        'department': profile.department, 'level': profile.level, 'photo': profile.photo,
      });
      if (!fromCloud) await _db.put('$owner::profile_cloud_pending', true);
    } finally { _writes--; }
    if (!fromCloud) CloudSync.queueSync();
  }
}
