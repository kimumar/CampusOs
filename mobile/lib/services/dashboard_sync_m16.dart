import 'auth_api.dart';

/// Shared account snapshot cache for referral, withdrawal, subscription,
/// entitlement and ambassador surfaces. Never persists private financial data.
class DashboardSyncM16 {
  DashboardSyncM16._();

  static Map<String, dynamic>? _snapshot;
  static String? _accountId;
  static int _sessionGeneration = -1;
  static DateTime? _receivedAt;
  static Future<Map<String, dynamic>>? _inFlight;
  static int _cacheEpoch = 0;
  static String? _authorityFingerprint;

  static String? _currentAccount() => AuthApi.account?['id']?.toString();

  static bool _belongsToCurrentSession() =>
      _snapshot != null &&
      _accountId != null &&
      _accountId == _currentAccount() &&
      _sessionGeneration == AuthApi.sessionGeneration && AuthApi.onlineSessionVerified &&
      _authorityFingerprint == AuthApi.remoteAccessFingerprint;

  static bool snapshotIsFresh(Map snapshot, {DateTime? now}) {
    final contract = snapshot['dashboard_contract'];
    final generatedRaw = contract is Map ? contract['generated_at'] : snapshot['generated_at'];
    final generated = DateTime.tryParse(generatedRaw?.toString() ?? '');
    final staleAfter = contract is Map && contract['stale_after_seconds'] is num
        ? (contract['stale_after_seconds'] as num).toInt()
        : (snapshot['stale_after_seconds'] is num ? (snapshot['stale_after_seconds'] as num).toInt() : 60);
    if (generated == null || staleAfter < 1 || staleAfter > 3600) return false;
    final current = now ?? DateTime.now();
    final age = current.toUtc().difference(generated.toUtc()).inSeconds;
    return age >= -30 && age <= staleAfter;
  }

  static bool isFresh({DateTime? now}) =>
      _belongsToCurrentSession() && _receivedAt != null &&
      snapshotIsFresh(_snapshot!, now: now);

  static Map<String, dynamic>? get current {
    if (!isFresh()) return null;
    return Map<String, dynamic>.from(_snapshot!);
  }

  static void adopt(dynamic value) {
    if (value is! Map || _currentAccount() == null || !AuthApi.onlineSessionVerified) return;
    final row = Map<String, dynamic>.from(value);
    final contract = row['dashboard_contract'];
    final digest = row['snapshot_sha256'];
    if (row['schema_version'] is! num || contract is! Map || digest is! String ||
        !RegExp(r'^[a-f0-9]{64}$').hasMatch(digest) ||
        row['referrals'] is! Map || row['withdrawals'] is! Map ||
        row['subscription'] is! Map || row['entitlements'] is! Map) {
      return;
    }
    if (contract['schema_version'] != row['schema_version'] ||
        row['account_id'] == null || row['account_id'].toString() != _currentAccount()) {
      return;
    }
    _cacheEpoch++;
    _snapshot = row;
    _accountId = _currentAccount();
    _sessionGeneration = AuthApi.sessionGeneration;
    _authorityFingerprint=AuthApi.remoteAccessFingerprint;
    _receivedAt = DateTime.now();
  }

  static Future<Map<String, dynamic>> load({bool force = false}) async {
    if (!force && isFresh()) return Map<String, dynamic>.from(_snapshot!);
    final pending = _inFlight;
    if (pending != null) {
      try {
        await pending;
      } catch (_) {
        // A concurrent invalidation can cancel the cache adoption, not the request.
      }
      if (isFresh()) return Map<String, dynamic>.from(_snapshot!);
    }
    final account = _currentAccount();
    final generation = AuthApi.sessionGeneration;
    final epoch = _cacheEpoch;
    if (account == null || !AuthApi.onlineSessionVerified) {
      throw StateError('A verified online account is required for a current dashboard.');
    }
    final future = _fetch(account, generation, epoch,AuthApi.remoteAccessFingerprint);
    _inFlight = future;
    try {
      return await future;
    } finally {
      if (identical(_inFlight, future)) _inFlight = null;
    }
  }

  static Future<Map<String, dynamic>> _fetch(String account, int generation, int epoch,String fingerprint) async {
    final result = await AuthApi.accountDashboardM16();
    if (account != _currentAccount() || generation != AuthApi.sessionGeneration) {
      throw StateError('Account changed while refreshing the dashboard.');
    }
    if (epoch != _cacheEpoch || !AuthApi.onlineSessionVerified || fingerprint!=AuthApi.remoteAccessFingerprint) {
      throw StateError('Dashboard changed while a refresh was in progress; refresh again.');
    }
    adopt(result);
    if (!isFresh()) throw StateError('The server returned an invalid or stale dashboard snapshot.');
    return Map<String, dynamic>.from(_snapshot!);
  }

  static void observePolicyRevision(String? revision) {
    if (_snapshot != null && (_snapshot!['policy_revision'] != revision || revision == null)) invalidate();
  }

  static void invalidate() {
    _cacheEpoch++;
    _inFlight = null;
    _snapshot = null;
    _accountId = null;
    _sessionGeneration = -1;
    _authorityFingerprint=null;
    _receivedAt = null;
  }
}
