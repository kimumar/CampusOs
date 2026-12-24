import 'package:flutter/foundation.dart';

/// Pure subscription display/access helpers. Never grants server authorization.
class Subscription055i {
  static Map<String, dynamic>? snapshot(Map<String, dynamic>? account) {
    final raw = account?['subscription'];
    return raw is Map ? Map<String, dynamic>.from(raw) : null;
  }

  static bool permits(Map<String, dynamic>? account, String feature) {
    final status = snapshot(account);
    if (status == null) return false; // Missing authority cannot grant protected access.
    final features = status['features'];
    return features is Map && features[feature] == true;
  }

  // Unsolicited ads require an affirmative current Free projection, not a
  // missing/disabled academic allowance. Unknown or contradictory paid state fails closed.
  static bool confirmedFree(Map<String,dynamic>? account) {
    final status=snapshot(account);
    return status?['paid_access']==false && status?['lifetime']!=true &&
      const {'trial','expired','no_trial','free'}.contains(status?['state']);
  }

  /// Premium duration is independent of trial/ordinary academic access.
  static bool currentPremium(Map<String,dynamic>? account,DateTime now) {
    final status=snapshot(account);
    if(status?['paid_access']!=true)return false;
    if(status?['lifetime']==true)return true;
    final raw=status?['paid_expires_at'];
    if(raw is! String || !RegExp(r'(Z|[+-]\d{2}:\d{2})$').hasMatch(raw))return false;
    final expiry=DateTime.tryParse(raw);
    return expiry?.isAfter(now)==true;
  }

  /// Compare the existing canonical projection at /me and signed grant issue.
  /// Same entitlement version does not imply identical current policy.
  static bool matchingOfflineProjection(Map<String,dynamic> account,Object? raw){
    final status=snapshot(account);
    if(status==null||raw is! Map||raw['account']!=account['id']?.toString())return false;
    for(final key in ['state','paid_access','academic_access','lifetime','entitlement_version','free_local_access','offline_hours','maintenance_mode']){
      if(!status.containsKey(key)||!raw.containsKey(key)||status[key]!=raw[key])return false;
    }
    for(final key in ['expires_at','paid_expires_at']){
      if(!status.containsKey(key)||!raw.containsKey(key))return false;
      final a=status[key],b=raw[key];
      if(a==null||b==null){if(a!=b)return false;}
      else if(a is! String||b is! String||DateTime.tryParse(a)==null||DateTime.tryParse(a)!=DateTime.tryParse(b)){return false;}
    }
    if(status['features'] is! Map||raw['features'] is! Map||!mapEquals(status['features'] as Map,raw['features'] as Map))return false;
    for(final key in ['paid_features','remote_disabled_features']){
      final a=status[key],b=raw[key];
      if(a is! List||b is! List||!listEquals(a,b))return false;
    }
    final pending=account['pending_legal_acknowledgements'];
    return pending is List && raw['legal_pending'] is bool && raw['legal_pending']==pending.whereType<Map>().any((r)=>const {'terms','privacy'}.contains(r['key']));
  }

  /// Free local identity has no subscription-duration cutoff (owner amendment R203).
  /// Caller must still validate the secure account/device witness and local policy.
  static bool freeOfflineCurrent(DateTime? verified,DateTime now) => verified!=null;

  /// A failed online check is not evidence of no internet or a revoked account.
  static bool recoverableVerification(int? status) => status==null || status==0 || status==408 || status==409 || status==429 || status>=500;
  static String verificationAvailability(int? status) {
    if(status==429)return 'Verification temporarily rate limited';
    if(status!=null && status>=500)return 'Campus Walk server temporarily unavailable';
    if(status==0 || status==408)return 'Campus Walk server could not be reached';
    return 'Online access awaiting verification';
  }

  static String prices(Map<String, dynamic>? account) {
    final monthly = account?['monthly_price_ngn'];
    if (monthly is! int || monthly <= 0) {
      return 'Connect to retrieve current monthly prices';
    }
    if (account?['monthly_sales_enabled'] == false) {
      return 'New purchases temporarily paused';
    }
    // Quarterly fields remain in the API for historical compatibility only.
    final status = snapshot(account);
    final intro = status?['monthly_intro_price_ngn'];
    if (status?['intro_eligible'] == true && intro is int && intro > 0) {
      return '₦$intro first month, then ₦$monthly/month';
    }
    return '₦$monthly monthly';
  }

  static String label(String? state) {
    switch (state) {
      case 'lifetime': return 'Lifetime complimentary access';
      case 'complimentary': return 'Complimentary access';
      case 'paid': return 'Paid subscription';
      case 'sponsored': return 'Sponsored Campus Walk Plus';
      case 'trial': return 'Free trial';
      case 'expired': return 'Campus Walk Free · Plus expired';
      case 'no_trial': return 'Campus Walk Free';
      case 'unverified': return 'Account verification required';
      default: return 'Access not yet verified';
    }
  }

  static Uri? checkoutUri(Object? raw) {
    if (raw is! String) return null;
    final uri = Uri.tryParse(raw);
    if (uri == null || uri.scheme != 'https' || uri.host.isEmpty ||
        uri.userInfo.isNotEmpty || uri.hasQuery || uri.hasFragment ||
        uri.port != 443 || uri.path != '/billing/') {
      return null;
    }
    return uri;
  }

  /// Website checkout is a web/PWA or permitted direct-APK action only.
  /// A native iOS surface never receives this CTA without a separate Apple
  /// storefront permission, and a Play build gets its own server policy UI.
  static bool websiteCheckoutAllowed({required bool isWeb, required bool isAndroid, required bool isIos, required Object? raw}) {
    if (isIos || (!isWeb && !isAndroid)) return false;
    return checkoutUri(raw) != null;
  }

  /// A Play consumption-only instruction is ordinary text, never a link.
  static String? playConsumptionInstruction(Map<String,dynamic>? status) {
    if (status?['purchase_mode'] != 'consumption_only') return null;
    final raw=status?['website_upgrade_origin'];
    if (raw is! String) return null;
    final uri=Uri.tryParse(raw);
    if(uri==null || uri.scheme!='https' || uri.host.isEmpty || uri.userInfo.isNotEmpty ||
        uri.hasQuery || uri.hasFragment || uri.port!=443 || !(uri.path.isEmpty || uri.path=='/')) {
      return null;
    }
    return 'To upgrade, open your browser and visit $raw. Sign in to your Campus Walk account to continue.';
  }
}
