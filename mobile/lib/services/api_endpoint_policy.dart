/// Validates the configured API origin before any credentials are transmitted.
///
/// Local HTTP remains available for development previews, including phones
/// connecting to a developer's LAN machine. Release builds require HTTPS.
class ApiEndpointPolicy {
  ApiEndpointPolicy._();

  static Uri validate(String rawBase, {required bool releaseMode}) {
    final value = rawBase.trim();
    final uri = Uri.tryParse(value);
    if (uri == null || !uri.hasAuthority || uri.host.isEmpty ||
        uri.userInfo.isNotEmpty || uri.hasQuery || uri.hasFragment ||
        (uri.scheme != 'http' && uri.scheme != 'https')) {
      throw const FormatException('Invalid Campus Walk API address.');
    }
    if (releaseMode && uri.scheme != 'https') {
      throw const FormatException('Campus Walk release builds require an HTTPS API.');
    }
    if (uri.scheme == 'http' && !_privateDevelopmentHost(uri.host)) {
      throw const FormatException('Plain HTTP is restricted to local development addresses.');
    }
    // Do not accept URLs that could silently change the expected API route.
    if (uri.path.isNotEmpty && uri.path != '/') {
      throw const FormatException('Campus Walk API address must be an origin only.');
    }
    return uri.replace(path: '', query: null, fragment: null);
  }

  static bool _privateDevelopmentHost(String host) {
    if (host == 'localhost' || host == '::1') return true;
    final parts = host.split('.');
    if (parts.length != 4) return false;
    final octets = <int>[];
    for (final part in parts) {
      final n = int.tryParse(part);
      if (n == null || n < 0 || n > 255 || '$n' != part) return false;
      octets.add(n);
    }
    return octets[0] == 10 || octets[0] == 127 ||
        (octets[0] == 192 && octets[1] == 168) ||
        (octets[0] == 172 && octets[1] >= 16 && octets[1] <= 31);
  }
}
