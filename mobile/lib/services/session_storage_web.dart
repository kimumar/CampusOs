// Browser preview uses an in-memory session only. No refresh tokens are
// written to localStorage, sessionStorage, cookies, or untrusted HTTP origins.
class SessionStorage {
  SessionStorage._();
  static String? _refresh;
  static Future<void> writeRefresh(String? token) async { _refresh = token; }
  static Future<String?> readRefresh() async => _refresh;
  static Future<void> clearRefresh() async { _refresh = null; }
  // Insecure HTTP browser preview never persists account claims or credentials.
  static Future<void> writeVerifiedAccount(Map<String, dynamic> _, {required String refresh, required String? certificate, required DateTime verifiedAt}) async {}
  static Future<Map<String, dynamic>?> readVerifiedAccount({String? refresh}) async => null;
  static Future<String> rotationOperation(String refresh) async => throw UnsupportedError("Native device proof required");
  static Future<void> beginRotation(String refresh,String operation) async {}
  static Future<void> prepareRotation(String old,String next,String operation) async {}
  static Future<void> clearRotation() async {}
  static Future<void> clearVerifiedAccount() async {}
}
