import 'dart:async';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:in_app_purchase/in_app_purchase.dart';
import 'package:in_app_purchase_android/in_app_purchase_android.dart';
import '../services/auth_api.dart';
import '../services/play_recovery_r79.dart';
import '../services/policy_refresh_m09.dart';
import '../services/subscription055i.dart';

/// Native billing. Live purchase flow is opt-in at build and server levels.
class PlayBillingM01 extends StatefulWidget {
  const PlayBillingM01({super.key, this.policySnapshotAvailable = true});
  final bool policySnapshotAvailable;
  @override
  State<PlayBillingM01> createState() => _PlayBillingM01State();
}
class _PlayBillingM01State extends State<PlayBillingM01> {
  final account = AuthApi.account?['id']?.toString();
  final epoch = AuthApi.sessionGeneration;
  final recovery = PlayRecoveryR79.instance;
  Map<String,dynamic>? status;
  bool busy = false;
  bool _policyCurrent=false;
  PolicyRefreshM09? _policyRefresh;
  bool awaitingStore = false;
  String? message;
  bool get same => epoch == AuthApi.sessionGeneration && account != null && account == AuthApi.account?['id']?.toString() && AuthApi.onlineSessionVerified;
  bool get android => PlayRecoveryR79.enabled;
  bool get sandbox => status?['sandbox'] != false;
  @override
  void initState() {
    super.initState();
    if (android) {
      recovery.updates.addListener(_purchaseUpdated);
      if(recovery.current) {message=recovery.message;awaitingStore=recovery.pending;}
      unawaited(load());
      _policyRefresh=PolicyRefreshM09(visible:()=>mounted&&ModalRoute.of(context)?.isCurrent==true,
        reload:()async{if(busy||awaitingStore)return false;await load();return mounted&&_policyCurrent;},
        invalidate:(){if(mounted)setState(()=>_policyCurrent=false);});
      _policyRefresh!.start();
    }
  }
  Future<void> load() async {
    try {
      final value = await AuthApi.playBillingStatusM01();
      if (!mounted || !same) return;
      if (value['sandbox'] != kDebugMode) throw StateError('Billing distribution mismatch');
      setState(() {status = value; _policyCurrent=true;});
    } catch (_) { if (mounted) setState(() {_policyCurrent=false;message = 'Google Play billing configuration is unavailable.';}); }
  }
  void _purchaseUpdated() {
    if (!mounted || !same || !recovery.current) return;
    setState(() {message=recovery.message;awaitingStore=recovery.pending;});
    unawaited(load());
  }
  Future<void> buy() async {
    if (busy || awaitingStore || !same || !_policyCurrent || !widget.policySnapshotAvailable) return;
    setState(() { busy = true; message = null; });
    try {
      final config = await AuthApi.playBillingStatusM01();
      if (!same || !mounted || config['purchase_allowed'] != true || config['sandbox'] != kDebugMode) throw StateError('Unavailable');
      if (!await InAppPurchase.instance.isAvailable()) throw StateError('Store unavailable');
      final product = config['product'] as String;
      final introKobo = config['intro_price_kobo'];
      final monthlyKobo = config['monthly_price_kobo'];
      final offerKobo = config['offer_price_kobo'] ?? introKobo;
      if (introKobo is! int || monthlyKobo is! int || introKobo <= 0 || monthlyKobo < introKobo || offerKobo is! int || offerKobo <= 0 || offerKobo > monthlyKobo) {
        throw StateError('Missing authoritative price');
      }
      final response = await InAppPurchase.instance.queryProductDetails({product});
      if (response.error != null || !mounted || !same) throw StateError('Product unavailable');
      final matching = response.productDetails.whereType<GooglePlayProductDetails>().where((p) {
        final index = p.subscriptionIndex;
        final offers = p.productDetails.subscriptionOfferDetails;
        if (index == null || offers == null || index >= offers.length) return false;
        final offer = offers[index];
        if (offer.basePlanId != config['base_plan'] || offer.offerId != config['offer'] || offer.installmentPlanDetails != null) return false;
        final phases = offer.pricingPhases;
        final intro = config['offer'] != null;
        if (phases.length != (intro ? 2 : 1)) return false;
        if (phases.any((phase) => phase.priceCurrencyCode != 'NGN' || phase.billingPeriod != 'P1M')) return false;
        if (intro && (phases.first.priceAmountMicros != offerKobo * 10000 || phases.first.billingCycleCount != 1)) return false;
        if (phases.last.priceAmountMicros != monthlyKobo * 10000 || phases.last.billingCycleCount != 0) return false;
        return p.currencyCode == 'NGN' && p.rawPrice == (intro ? offerKobo : monthlyKobo) / 100 && p.offerToken != null;
      }).toList();
      if (matching.length != 1) throw StateError('Configured plan not found');
      final plan = matching.single;
      final binding = config['account_binding'] as String;
      if (!sandbox) {
        final reservation = await AuthApi.playReserveM01({for(final k in ['offer','offer_price_kobo','promotion_campaign_id','intro_price_kobo','monthly_price_kobo']) k:config[k]});
        if (!mounted || !same || reservation['price_confirmed'] != true || reservation['offer'] != config['offer'] || reservation['offer_price_kobo'] != config['offer_price_kobo'] || reservation['promotion_campaign_id'] != config['promotion_campaign_id'] || reservation['account_binding'] != binding || reservation['intro_price_kobo'] != introKobo || reservation['monthly_price_kobo'] != monthlyKobo) throw StateError('Reservation mismatch');
      }
      if (!mounted || !same) return;
      setState(() => awaitingStore = true);
      final opened = await InAppPurchase.instance.buyNonConsumable(purchaseParam: GooglePlayPurchaseParam(productDetails: plan, applicationUserName: binding, offerToken: plan.offerToken));
      if (!opened && mounted) setState(() { awaitingStore = false; message = 'Google Play did not open the purchase screen.'; });
    } catch (_) { if (mounted) setState(() { awaitingStore = false; message = 'Subscription is unavailable or awaiting reconciliation. Restore purchases before retrying.'; }); }
    finally { if (mounted) setState(() => busy = false); }
  }
  Future<void> restore() async {
    if (busy || !same) return;
    setState(() { busy = true; });
    try {
      await recovery.recover(manual:true);
      if (mounted && same) setState(() { awaitingStore = recovery.current && recovery.pending; });
    } catch (_) { if (mounted) setState(() => message = 'Restore unavailable. Try again when connected.'); }
    finally { if (mounted) setState(() => busy = false); }
  }
  @override
  void dispose() { _policyRefresh?.dispose(); recovery.updates.removeListener(_purchaseUpdated); super.dispose(); }
  @override
  Widget build(BuildContext context) {
    if (!android || status?['enabled'] != true || !same) return const SizedBox.shrink();
    final mode=status?['purchase_mode'];
    final consumptionInstruction=Subscription055i.playConsumptionInstruction(status);
    return Card(child: Padding(padding: const EdgeInsets.all(12), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(sandbox ? 'Google Play license testing only. Do not use a real payment method.' : 'Manage or cancel future payments in Google Play subscriptions.'),
      if (status?['purchase_allowed'] == true && status?['promotion_campaign_id'] != null) Text('Google Play offer: NGN ${(status!['offer_price_kobo'] as int)/100} for one month, then NGN ${(status!['monthly_price_kobo'] as int)/100} monthly.'),
      if (mode=='consumption_only' && consumptionInstruction!=null) Text(consumptionInstruction),
      if (mode=='consumption_only' && consumptionInstruction==null) const Text('New Google Play purchases are paused in this version. Existing subscriptions remain supported; restore purchases if needed.'),
      if (mode=='not_applicable') const Text('New Google Play purchases are unavailable in this distribution. Existing Google Play subscriptions can still be restored.'),
      if (status?['purchase_allowed'] != true && mode!='consumption_only' && mode!='not_applicable') const Text('New subscription unavailable. Restore purchases or wait for existing access and payment checks to finish.'),
      if (mode!='consumption_only' && mode!='not_applicable') FilledButton(onPressed: busy || awaitingStore || !_policyCurrent || !widget.policySnapshotAvailable || status?['purchase_allowed'] != true ? null : buy, child: Text(sandbox ? 'Test Google Play subscription' : 'Subscribe with Google Play')),
      OutlinedButton(onPressed: busy ? null : restore, child: Text(sandbox ? 'Restore test purchases' : 'Restore purchases')),
      if (message != null) Text(message!),
    ])));
  }
}
