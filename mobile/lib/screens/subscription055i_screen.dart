import '../widgets/study_visual_m08.dart';
import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';
import 'package:url_launcher/url_launcher.dart';
import '../services/auth_api.dart';
import '../services/dashboard_sync_m16.dart';
import '../services/policy_refresh_m09.dart';
import '../services/subscription055i.dart';
import '../widgets/play_billing_m01.dart';

class Subscription055iScreen extends StatefulWidget {
  const Subscription055iScreen({super.key});
  @override
  State<Subscription055iScreen> createState() => _Subscription055iScreenState();
}

class _Subscription055iScreenState extends State<Subscription055iScreen> {
  final int session=AuthApi.sessionGeneration;
  final String? accountId = AuthApi.account?['id']?.toString();
  Map<String, dynamic>? data;
  bool busy = false;
  late final PolicyRefreshM09 _policyRefresh;
  String? message;
  bool get sameAccount => session==AuthApi.sessionGeneration && accountId != null && accountId == AuthApi.account?['id']?.toString();
  bool get _websiteCheckoutAllowed => Subscription055i.websiteCheckoutAllowed(
    isWeb:kIsWeb,
    isAndroid:!kIsWeb && defaultTargetPlatform==TargetPlatform.android,
    isIos:!kIsWeb && defaultTargetPlatform==TargetPlatform.iOS,
    raw:data?['billing_url'],
  );

  Future<void> _openWebsiteCheckout() async {
    final uri=Subscription055i.checkoutUri(data?['billing_url']);
    if(uri==null || !_websiteCheckoutAllowed)return;
    try {
      await refresh();
      if(!mounted||!sameAccount||!AuthApi.onlineSessionVerified||!_websiteCheckoutAllowed||Subscription055i.checkoutUri(data?['billing_url'])!=uri)return;
      final opened=await launchUrl(uri,mode:kIsWeb?LaunchMode.platformDefault:LaunchMode.externalApplication);
      if(!opened && mounted)setState(()=>message='Website checkout could not be opened. Sign in to Campus Walk on its official website and open Subscription.');
    } catch (_) {
      if(mounted)setState(()=>message='Website checkout could not be opened. Sign in to Campus Walk on its official website and open Subscription.');
    }
  }

  @override
  void initState() {
    super.initState();
    _policyRefresh = PolicyRefreshM09(visible: () => mounted && ModalRoute.of(context)?.isCurrent == true,
      reload: () async { if (busy) return false; await refresh(); return mounted && data != null; },
      invalidate: () { if (mounted) setState(() => data = null); },
      onVerified: () { if (mounted) setState(() {}); });
    _policyRefresh.start();
  }

  @override void dispose() { _policyRefresh.dispose(); super.dispose(); }

  Future<void> refresh({bool force = true}) async {
    if (busy || !mounted) return;
    setState(() { busy = true; message = null; data = null; });
    try {
      await AuthApi.loadMe();
      final dashboard = await DashboardSyncM16.load(force: force);
      final raw = dashboard['subscription'];
      if (raw is! Map) throw StateError('Subscription snapshot unavailable');
      final result = Map<String,dynamic>.from(raw);
      result['dashboard_snapshot_sha256'] = dashboard['snapshot_sha256'];
      result['dashboard_generated_at'] = dashboard['dashboard_contract']?['generated_at'];
      result['entitlements_snapshot'] = dashboard['entitlements'];
      if (!mounted || !sameAccount) return;
      setState(() => data = result);
    } catch (_) {
      if (mounted) setState(() => message = 'Reconnect to verify your current subscription. No payment has been requested.');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final current = sameAccount && AuthApi.onlineSessionVerified && _policyRefresh.isVerified ? data : null;
    final state = current?['state']?.toString();
    final localFree=sameAccount && !AuthApi.onlineSessionVerified && AuthApi.freeLocalAccess && !AuthApi.currentPremiumAccess;
    final policy = current?['policy'];
    final expires = DateTime.tryParse((current?['expires_at'] ?? '').toString())?.toLocal();
    final paymentRows = current?['payments'];
    final plans = current?['plans'];
    final pending = current?['checkout_pending'] == true || current?['intro_checkout_pending'] == true;
    return Scaffold(appBar: AppBar(title: const Text('Subscription & access')),
      body: ListView(padding: const EdgeInsets.all(20), children: [
        const StudyHeroM08(title: 'Make the most of Campus Walk', subtitle: 'Free keeps your academic essentials available. Plus adds unlimited advanced usage and career access.', icon: Icons.workspace_premium_outlined, eyebrow: 'YOUR MEMBERSHIP'),const SizedBox(height:12),
        if (busy) const LinearProgressIndicator(),
        Text(localFree?'Campus Walk Free · local access':Subscription055i.label(state), style: Theme.of(context).textTheme.headlineSmall),
        if(localFree)const Text('Your approved local academic tools remain available. Reconnect to verify current Plus access.'),
        if (expires != null) Text('Current academic access until $expires'),
        if (state == 'lifetime') const Text('No renewal or payment required.'),
        if (state == 'sponsored') ...[
          const Text('Your Plus access is funded by a sponsor. No payment is required during the funded period. When it ends, Free access and your records remain available.'),
          const SizedBox.shrink(),
        ],
        const SizedBox(height: 12),
        if (current != null) ...[
          ExpansionTile(title:const Text('Verification details'),children:[ListTile(title:const Text('Last synchronized'),subtitle:Text('${current['dashboard_generated_at'] ?? 'Unknown'}'))]),
          if (current['entitlements_snapshot'] is Map) Text('Access state: ${(current['entitlements_snapshot'] as Map)['state'] ?? 'Unavailable'} · session quota: ${current['session_quota'] ?? 'Unavailable'}'),
          if (plans is List) ...[
            for (final plan in plans.whereType<Map>())
              if (plan['enabled'] == true) Card(child: ListTile(
                leading: Icon(plan['primary'] == true ? Icons.calendar_month : Icons.event_available),
                title: Text('${plan['label']} · ₦${plan['price_ngn']}'),
                subtitle: Text(plan['primary'] == true ? 'Primary plan · one month' : '${plan['months']} months prepaid'),
              )),
            if (!plans.whereType<Map>().any((p) => p['enabled'] == true))
              const Text('New purchases are temporarily paused. Existing paid access remains unchanged.'),
          ] else Text('Current monthly price: ₦${current['monthly_price_ngn'] ?? 'Unavailable'}'),
          if (policy is Map) Text('Eligible academic trial: ${policy['trial_days']} days. Free access continues after the trial.'),
          if (pending) const Text('A payment is awaiting reconciliation. Do not pay twice. Refresh your access or contact support.'),
          Text('First eligible paid month: ₦${current['monthly_intro_price_ngn']}; subsequent months: ₦${current['monthly_price_ngn']}.'),
          Text('Offline Plus authorization: up to ${current['offline_hours']} hours on eligible devices, never beyond access expiry.'),
          const Text('Approved Free local academic tools have no offline duration limit. Premium access requires valid signed authorization; online services require verification.'),
          if (const {'compat-online','private-hardware'}.contains(current['distribution_profile']) && Subscription055i.checkoutUri(current['billing_url']) != null)
            const Text('Website Paystack subscriptions require manual renewal. Review the amount and billing terms on the secure checkout page before confirming.'),
          if (const {'compat-online','private-hardware'}.contains(current['distribution_profile']) && Subscription055i.checkoutUri(current['billing_url']) == null && state != 'lifetime' && state != 'complimentary' && state != 'sponsored')
            const Text('Website checkout is not currently available for this account or deployment. Existing access is unchanged.'),
          if (current['distribution_profile']=='store' && !kIsWeb && defaultTargetPlatform==TargetPlatform.android)
            const Text('Existing Google Play subscriptions renew automatically unless cancelled. Review the billing interval, introductory price and subsequent price in Google Play before confirming.'),
          if (current['distribution_profile']=='store' && !kIsWeb && defaultTargetPlatform==TargetPlatform.iOS)
            const Text('Payment options follow the applicable App Store storefront policy. No website purchase action is offered in this iOS app.'),
          const SizedBox(height: 12),
          const Text('Connect notices, Study Circles and WorkLife recommendations are available on Free. Campus Opportunities and Campus Gigs require verified Plus access. Quick CV has a Free export allowance.'),
          if (current['session_quota'] is Map) Text(current['session_quota']['limited'] == true ? 'Study Circles: ${current['session_quota']['limit']} sessions per ${current['session_quota']['window_days']} days; ${current['session_quota']['remaining']} remaining.' : 'Your current academic access includes unlimited collaborative study sessions.'),
          if (state != 'lifetime' && state != 'complimentary' && state != 'sponsored' && _websiteCheckoutAllowed && !pending)
            OutlinedButton.icon(onPressed:busy?null:_openWebsiteCheckout,icon:const Icon(Icons.open_in_new),label:const Text('Continue to secure website checkout')),
          if (state != 'lifetime' && state != 'complimentary' && state != 'sponsored' && !_websiteCheckoutAllowed && !kIsWeb && defaultTargetPlatform==TargetPlatform.iOS)
            const Text('In-app purchase options depend on the applicable App Store storefront policy.'),
          if (state != 'lifetime' && state != 'complimentary' && state != 'sponsored' && !_websiteCheckoutAllowed && !kIsWeb && defaultTargetPlatform==TargetPlatform.android)
            const Text('Available Google Play purchase options appear below when enabled for this distribution.'),
          const Divider(),
          const Text('Recent payments', style: TextStyle(fontWeight: FontWeight.bold)),
          if (paymentRows is List && paymentRows.isEmpty) const Text('No recorded payments.'),
          if (paymentRows is List) for (final row in paymentRows.whereType<Map>())
            ListTile(title: Text('${row['plan']} · ₦${row['amount_ngn']}'), subtitle: Text(row['verified'] == true ? 'Verified · ${row['verified_at'] ?? ''}' : (row['checkout_resolution'] == 'settled' ? 'Test receipt recorded · no live access' : row['checkout_resolution'] == 'retryable' ? 'Provider confirmed failure' : row['checkout_resolution'] == 'review' ? 'Requires review' : 'Awaiting verification'))),
        ] else const Text('Connect to retrieve authoritative status and prices.'),
        // Keep the purchase stream listener mounted while a policy refresh is in flight.
        if (sameAccount) PlayBillingM01(key: const ValueKey('policy-billing'), policySnapshotAvailable: current != null),
        if (sameAccount && !kIsWeb && defaultTargetPlatform == TargetPlatform.android)
          OutlinedButton.icon(
            icon: const Icon(Icons.manage_accounts_outlined),
            label: const Text('Manage or cancel Google Play subscriptions'),
            onPressed: () async {
              try {
                final opened = await launchUrl(Uri.https('play.google.com', '/store/account/subscriptions'), mode: LaunchMode.externalApplication);
                if (!opened && mounted) setState(() => message = 'Open Google Play, then Payments & subscriptions to manage your subscription.');
              } catch (_) {
                if (mounted) setState(() => message = 'Open Google Play, then Payments & subscriptions to manage your subscription.');
              }
            },
          ),
        if (message != null) Text(message!),
        OutlinedButton(onPressed: busy ? null : refresh, child: const Text('Refresh access status')),
      ]));
  }
}
