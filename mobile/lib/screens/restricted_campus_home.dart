import '../widgets/feature_help_m01.dart';
import '../widgets/study_visual_m08.dart';
import 'privacy054.dart';
import 'local_inbox053_screen.dart';
import 'campus_network050.dart';
import 'worklife_tools_screen056.dart';
import 'trust_settings052.dart';
import 'subscription055i_screen.dart';
import '../services/subscription055i.dart';
import '../services/policy_refresh_m09.dart';
import 'package:flutter/material.dart';

import '../services/auth_api.dart';
import '../services/trust052.dart';
import '../services/profile_storage.dart';

/// Restricted account shell for unavailable or denied account authority.
/// Free or expired Plus local ownership alone never triggers this shell.
class RestrictedCampusHome extends StatefulWidget {
  const RestrictedCampusHome({super.key, required this.onRetry, required this.onLogout, this.verificationError = ''});
  final Future<void> Function() onRetry;
  final Future<void> Function() onLogout;
  final String verificationError;
  @override State<RestrictedCampusHome> createState() => _RestrictedCampusHomeState();
}

class _RestrictedCampusHomeState extends State<RestrictedCampusHome> {
  late final PolicyRefreshM09 _policyRefresh;
  bool _policyCurrent=false;
  @override void initState(){super.initState();
    _policyRefresh=PolicyRefreshM09(visible:()=>mounted&&ModalRoute.of(context)?.isCurrent==true,
      reload:()async{await AuthApi.loadMe();return mounted&&AuthApi.onlineSessionVerified;},
      invalidate:(){if(mounted)setState(()=>_policyCurrent=false);},
      onVerified:(){if(mounted)setState(()=>_policyCurrent=true);});
    _policyRefresh.start();
  }
  @override void dispose(){_policyRefresh.dispose();super.dispose();}
  bool profile = false;
  bool appealing=false;
  Future<void> appealTrial() async {
    if(appealing)return;
    setState(()=>appealing=true);
    final controller=TextEditingController();
    try {
      final status=await AuthApi.trialAppealStatus();
      if(!mounted)return;
      final results=status['results'];
      final String? detail=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Trial identity review'),content:Column(mainAxisSize:MainAxisSize.min,children:[

        if(results is List && results.isNotEmpty)Text('Most recent case: ${results.first['status']} · ${results.first['resolution']}'),
        if(status['eligible']==true)TextField(controller:controller,maxLength:1000,decoration:const InputDecoration(labelText:'Explain why the trial decision may be incorrect')),
        if(status['eligible']!=true)const Text('No trial identity exception is currently available. Contact support if this is incorrect.')
      ]),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close')),if(status['eligible']==true)FilledButton(onPressed:()=>Navigator.pop(ctx,controller.text.trim()),child:const Text('Submit for review'))]));
      if(detail!=null && detail.isNotEmpty){await AuthApi.submitTrialAppeal(detail);if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Your appeal was recorded for owner review.')));}
    }catch(e){if(mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(e.toString())));}
    finally{controller.dispose();if(mounted)setState(()=>appealing=false);}
  }
  String get firstName {
    final name = ProfileStorage.load().name.trim();
    return name.isEmpty ? 'scholar' : name.split(' ').first;
  }

  @override Widget build(BuildContext context) {
    final account = AuthApi.account;
    final state = Subscription055i.snapshot(account)?['state'];
    final genuinelyExpired = state == 'expired' || state == 'no_trial';
    final explanation = widget.verificationError.isNotEmpty ? widget.verificationError : AuthApi.onlineSessionVerified && genuinelyExpired
      ? 'No current academic entitlement. Your records are safe. View subscription options or request a review if this is incorrect.'
      : 'Access needs verification. Connect to the internet to check your current subscription before making any payment.';
    return Scaffold(
      appBar: AppBar(title: const Text('Campus Walk')),
      bottomNavigationBar: NavigationBar(selectedIndex: profile ? 1 : 0,
        onDestinationSelected: (index) => setState(() => profile = index == 1),
        destinations: const [NavigationDestination(icon:Icon(Icons.home_outlined), label:'Home'),
          NavigationDestination(icon:Icon(Icons.person_outline), label:'Profile')]),
      body: SafeArea(child: Center(child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 560),
        child: ListView(padding: const EdgeInsets.all(24), children: [
          if (!profile) ...[
            StudyHeroM08(title:'Welcome back, $firstName',subtitle:explanation,icon:Icons.school_outlined,eyebrow:'YOUR CAMPUS WALK'),
            const SizedBox(height: 20),
            Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                const Text('Campus Walk Plus', style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
                const SizedBox(height: 8),
                Text(AuthApi.onlineSessionVerified && _policyCurrent ? Subscription055i.prices(account) : 'Connect to retrieve current prices'),
                const SizedBox(height: 8),
                OutlinedButton(onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const Subscription055iScreen())), child: const Text('Subscription details')),
              ]))),
            if (AuthApi.onlineSessionVerified && AuthApi.account?['cwic_available'] == true) ...[
              OutlinedButton(onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const CampusModuleScreen(module: CampusModule055nf.connect))), child: const Text('Campus Connect')),
              OutlinedButton(onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const WorkLifeToolsScreen056())), child: const Text('WorkLife Tools')),
            ],
            const SizedBox(height: 20),
            FilledButton.icon(onPressed: widget.onRetry, icon: const Icon(Icons.wifi),
              label: const Text('Reconnect and verify access')),
            if(CampusTrust.enabled && account?['trial_ends_at']==null && account?['email_verified']==true)TextButton(onPressed:appealing?null:appealTrial,child:const Text('Request a trial identity review')),
            const SizedBox(height: 10),
            OutlinedButton.icon(onPressed: () => showModalBottomSheet<void>(
                context: context, isScrollControlled: true, showDragHandle: true,
                builder: (_) => const BasicCgpaCalculator()),
              icon: const Icon(Icons.calculate_outlined), label: const Text('Free GPA calculator')),
          ] else ...[
            Text('My Profile', style: Theme.of(context).textTheme.headlineMedium),
            const SizedBox(height: 16),
            ListTile(leading: const Icon(Icons.person), title: Text(firstName),
              subtitle: Text((account?['email'] ?? '').toString())),
            if (AuthApi.account?['cwic_available'] == true && AuthApi.onlineSessionVerified) ...[
              ListTile(leading: const Icon(Icons.privacy_tip_outlined), title: const Text('Privacy and rights'), onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const CampusPrivacy054()))),
              ListTile(leading: const Icon(Icons.notifications_none), title: const Text('Campus notifications'), onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const LocalInbox053Screen()))),
            ],
            if(CampusTrust.localBiometrics || CampusTrust.enabled) ListTile(leading: const Icon(Icons.security),title: const Text('Account security'),onTap:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const TrustSettings052()))),
            const ListTile(leading: Icon(Icons.lock_outline),
              title: Text('Academic records preserved'),
              subtitle: Text('Your saved information remains on this device.')),
          ],
          const SizedBox(height: 16),
          TextButton.icon(onPressed: widget.onLogout,
            icon: const Icon(Icons.logout), label: const Text('Log out')),
        ])))),
    );
  }
}


/// Lightweight calculator available inside the free Home screen.
/// It does not read or change any saved academic records.
class BasicCgpaCalculator extends StatefulWidget {
  const BasicCgpaCalculator({super.key});
  @override State<BasicCgpaCalculator> createState() => _BasicCgpaCalculatorState();
}

class _BasicCgpaCalculatorState extends State<BasicCgpaCalculator> {
  final units = List.generate(5, (_) => TextEditingController());
  final grades = List.filled(5, 'A');
  int scale = 5;
  String answer = '';

  @override void dispose() {
    for (final controller in units) { controller.dispose(); }
    super.dispose();
  }

  void calculate() {
    var totalUnits = 0;
    var points = 0.0;
    for (var i = 0; i < 5; i++) {
      final value = units[i].text.trim();
      if (value.isEmpty) continue;
      final credit = int.tryParse(value);
      if (credit == null || credit < 1 || credit > 15) {
        setState(() => answer = 'Enter valid credit units (1–15) for each course.');
        return;
      }
      totalUnits += credit;
      final gradePoint = <String, int>{'A':scale, 'B':scale - 1,
        'C':scale - 2, 'D':scale - 3, 'E':scale == 5 ? 1 : 0, 'F':0}[grades[i]]!;
      points += credit * gradePoint;
    }
    setState(() => answer = totalUnits == 0 ? 'Enter at least one course.'
      : 'Your estimated GPA: ${(points / totalUnits).toStringAsFixed(2)} / $scale');
  }

  @override Widget build(BuildContext context) => SafeArea(child: Padding(
    padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: ConstrainedBox(constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * .85),
      child: ListView(padding: const EdgeInsets.all(20), shrinkWrap:true, children: [
        Text('Free GPA calculator', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 6),
        const Text('An estimate using course credit units. No results are saved.'),
        const FeatureHelpM01(feature: 'Free GPA calculator', steps: ['Choose your institution’s grading scale.', 'Enter credit units and grades for each course.', 'Tap Calculate GPA to view the estimate.']),
        DropdownButton<int>(value: scale, items: const [
          DropdownMenuItem(value:5, child:Text('5-point scale')),
          DropdownMenuItem(value:4, child:Text('4-point scale'))],
          onChanged: (v) => setState(() {scale = v ?? 5; answer = ''; })),
        for (var i = 0; i < 5; i++) Padding(padding: const EdgeInsets.symmetric(vertical: 6),
          child: Row(children: [
            Expanded(child: TextField(controller: units[i], keyboardType: TextInputType.number,
              decoration: InputDecoration(border: const OutlineInputBorder(), labelText: 'Course ${i + 1} units'))),
            const SizedBox(width: 12),
            DropdownButton<String>(value: grades[i], items: const ['A','B','C','D','E','F']
                .map((grade) => DropdownMenuItem(value:grade, child:Text(grade))).toList(),
              onChanged: (value) => setState(() => grades[i] = value ?? 'A')),
          ])),
        const SizedBox(height: 16),
        FilledButton(onPressed: calculate, child: const Text('Calculate GPA')),
        if (answer.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 16),
          child: Text(answer, style: Theme.of(context).textTheme.titleMedium)),
      ]))));
}
