import 'package:hive_ce_flutter/hive_flutter.dart';
import 'auth_api.dart';
import 'account_scope.dart';

/// Only opaque IDs, read state and expiration are persisted; no announcement
/// title, body, academic scope, or route is stored on disk. Each online refresh
/// replaces the snapshot, so membership/entitlement revocation removes old IDs.
class LocalInbox053 {
  static Future<Box<dynamic>>? _opening;
  static Future<Box<dynamic>> _box() => _opening ??= Hive.openBox<dynamic>('cw_inbox053');
  static const _kinds = {'connect', 'circle', 'opportunity', 'ambassador_report','service_notice'};
  static String get _account => AccountScope.id;
  static String _key(String account) => '$account::inbox053';
  static bool _same(String account) => AuthApi.account?['id']?.toString() == account;
  static List<Map<String,dynamic>> _valid(Object? raw) {
    final now = DateTime.now().toUtc();
    if (raw is! List) return [];
    final result = <Map<String,dynamic>>[];
    final seen = <String>{};
    for (final entry in raw.take(200)) {
      if (entry is! Map) continue;
      final key = entry['key'];
      final kind = entry['kind'];
      final expiry = DateTime.tryParse((entry['expires_at'] ?? '').toString());
      if (key is! String || !RegExp(r'^(connect|circle|opportunity|ambassador_report|service_notice):[1-9][0-9]{0,18}$').hasMatch(key) || !_kinds.contains(kind) || !key.startsWith('$kind:') || expiry == null || !expiry.isAfter(now)) continue;
      if (!seen.add(key)) continue;
      result.add({'key':key,'kind':kind,'expires_at':expiry.toUtc().toIso8601String(),'read':entry['read']==true});
    }
    return result;
  }
  static Future<List<Map<String,dynamic>>> local() async {
    final generation=AuthApi.sessionGeneration;
    final a = _account; final box = await _box();
    if (!_same(a)||generation!=AuthApi.sessionGeneration) return [];
    final list = _valid(box.get(_key(a)));
    // Expired IDs are removed without storing historical announcement content.
    await box.put(_key(a), list);
    return _same(a)&&generation==AuthApi.sessionGeneration ? list : [];
  }
  static Future<List<Map<String,dynamic>>> refresh() async {
    final generation=AuthApi.sessionGeneration;
    final a = _account; final data = await AuthApi.cwic('inbox/');
    final box = await _box();
    if (!_same(a) || generation != AuthApi.sessionGeneration) return [];
    final prior = {for(final row in _valid(box.get(_key(a)))) row['key']:row['read']};
    final raw = data['results'];
    if (raw is! List) throw const FormatException('Invalid inbox');
    final unique = <String,Map<String,dynamic>>{};
    for (final row in _valid(raw)) {
      row['read'] = prior[row['key']] == true;
      unique[row['key'] as String] = row;
    }
    await box.put(_key(a),unique.values.toList());
    if (!_same(a) || generation != AuthApi.sessionGeneration) return [];
    // Current authorized titles/routes are in memory only.
    final live = <Map<String,dynamic>>[];
    for (final row in raw) {
      if (row is! Map || !unique.containsKey(row['key'])) continue;
      final value = unique.remove(row['key'])!;
      live.add({...value,'title':(row['title']??'').toString(),'path':(row['path']??'').toString(),'body':(row['body']??'').toString()});
    }
    return live;
  }
  static Future<void> markRead(String key) async {
    final generation=AuthApi.sessionGeneration;
    final a = _account; final box = await _box();
    if (!_same(a)||generation!=AuthApi.sessionGeneration) return;
    final rows = _valid(box.get(_key(a)));
    for(final row in rows) { if(row['key']==key) row['read']=true; }
    await box.put(_key(a),rows);
  }
}
