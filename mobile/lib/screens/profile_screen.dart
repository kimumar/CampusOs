import '../widgets/sponsor_placement_r70.dart';
import 'support_chat_r182.dart';
import '../services/academic_change056.dart';
import '../services/bounded_image_r123.dart';
import 'brain_sync_r105.dart';
import '../core/image_memory_r108.dart';
import '../services/academic_metadata_sync_r98.dart';
import 'ambassador_m16_screen.dart';
import 'dart:math';
import '../widgets/campus_route056y.dart';
import '../widgets/study_visual_m08.dart';
import 'local_inbox053_screen.dart';
import 'privacy054.dart';
import 'subscription055i_screen.dart';
import '../services/subscription055i.dart';
import 'trust_settings052.dart';
import '../services/trust052.dart';
import 'manual_backup051_screen.dart';
import 'package:flutter/services.dart';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import '../main.dart';
import '../services/profile_storage.dart';
import '../services/account_scope.dart';
import '../services/progress_delta_r96.dart';
import '../services/auth_api.dart';
import '../services/dashboard_sync_m16.dart';
import '../services/policy_refresh_m09.dart';
import '../services/cloud_sync.dart';
import '../services/academic_notifications.dart';
import '../widgets/campus_telegram056.dart';

class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key, required this.appearance, required this.onAppearanceChanged, required this.onLogout, this.active=true});
  final bool active;
  final CampusAppearance appearance;
  final ValueChanged<CampusAppearance> onAppearanceChanged;
  final Future<void> Function() onLogout;
  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  static const institutionTypes = ['Federal University', 'State University', 'Private University', 'Federal Polytechnic', 'State Polytechnic', 'Private Polytechnic'];
  late StudentProfile _profile;
  bool _saving = false;
  @override
  void initState() { super.initState(); _profile = ProfileStorage.load();
    _policyRefresh=PolicyRefreshM09(visible:()=>mounted&&widget.active&&ModalRoute.of(context)?.isCurrent==true,
      reload:()async{await AuthApi.loadMe();return mounted&&AuthApi.onlineSessionVerified;},
      invalidate:(){if(mounted)setState(()=>_policyCurrent=false);},
      onVerified:(){if(mounted)setState(()=>_policyCurrent=true);});
    _policyRefresh.start();
  }
  @override void didUpdateWidget(covariant ProfileScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if(widget.active&&!oldWidget.active) {
      _profile=ProfileStorage.load();
      _policyCurrent=false;
      WidgetsBinding.instance.addPostFrameCallback((_) { if(mounted&&widget.active) _policyRefresh.refreshOnReveal(); });
    }
  }
  late final PolicyRefreshM09 _policyRefresh;
  bool _policyCurrent=false;
  @override void dispose(){_policyRefresh.dispose();super.dispose();}
  Color get _accent => Theme.of(context).colorScheme.primary;
  Color get _muted => Theme.of(context).colorScheme.onSurfaceVariant;

  bool _progressConsentBusy=false;
  Future<void> _progressSyncConsentR215() async {
    if(_progressConsentBusy||!AccountScope.active)return;
    final owner=AccountScope.id, epoch=AuthApi.sessionGeneration, generation=AccountScope.generation;
    final current=ProfileStorage.progressSyncConsentR215(owner);
    _progressConsentBusy=true;
    try{
      final enabled=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
        title:const Text('Automatic progress sync'),
        content:Text(current.isOdd?'Stop future automatic sharing of daily study goal counts from this device? Previously shared counts remain available for explicit review or removal.':'Allow this device to sync only daily assigned/completed goal counts when connected? Documents, notes, chat history and actual study records stay on this device. You can turn this off at any time.'),
        actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,!current.isOdd),child:Text(current.isOdd?'Turn off':'Allow sync'))]));
      if(enabled==null||!mounted||!AccountScope.active||AccountScope.id!=owner||AccountScope.generation!=generation||AuthApi.sessionGeneration!=epoch||ProfileStorage.progressSyncConsentR215(owner)!=current)return;
      await ProfileStorage.setProgressSyncConsentR215(owner,enabled);
      if(!mounted||AuthApi.sessionGeneration!=epoch||AccountScope.generation!=generation)return;
      ProgressDeltaR96.stop();if(enabled)CloudSync.queueSync();setState((){});
    }catch(_){if(mounted&&AuthApi.sessionGeneration==epoch)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Could not update progress sharing. Review the current setting.')));}
    finally{_progressConsentBusy=false;}
  }
  Future<void> _reviewProfileSyncR96() async {
    final owner = AuthApi.account?['id']?.toString();
    if (owner == null) return;
    final generation = AuthApi.sessionGeneration;
    final revision = ProfileStorage.revision;
    final local = ProfileStorage.load();
    try {
      final remote = await AuthApi.profileSnapshotR96();
      if (!mounted || generation != AuthApi.sessionGeneration || revision != ProfileStorage.revision) return;
      final choice = await showDialog<bool>(context:context,builder:(dialogContext)=>AlertDialog(
        title: const Text('Review profile versions'),
        content: SingleChildScrollView(child:Column(crossAxisAlignment:CrossAxisAlignment.start,mainAxisSize:MainAxisSize.min,children:[
          const Text('This device',style:TextStyle(fontWeight:FontWeight.bold)),
          Text([local.name,local.institutionType,local.institution,local.department,local.level].join('\n')),
          const SizedBox(height:12),
          const Text('Server',style:TextStyle(fontWeight:FontWeight.bold)),
          Text(['preferred_name','institution_type','institution','department','level'].map((key)=>(remote[key]??'').toString()).join('\n')),
          const SizedBox(height:12),
          const Text('Choose the version to keep. This affects profile text only, not study records, your photo or privacy preferences.'),
        ])),
        actions:[TextButton(onPressed:()=>Navigator.pop(dialogContext),child:const Text('Cancel')),
          TextButton(onPressed:()=>Navigator.pop(dialogContext,false),child:const Text('Use server')),
          FilledButton(onPressed:()=>Navigator.pop(dialogContext,true),child:const Text('Use this device'))],
      ));
      if (choice == null || !mounted) return;
      await CloudSync.resolveProfileR96(owner:owner,generation:generation,revision:revision,shownRemote:remote,keepDevice:choice);
      if (mounted && generation == AuthApi.sessionGeneration) {
        setState(()=>_profile=ProfileStorage.load());
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Profile synchronized.')));
      }
    } catch (_) {
      if (mounted && generation == AuthApi.sessionGeneration) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Could not confirm profile sync. Review the latest versions and retry.')));
    }
  }

  Future<void> _universityPreferenceM27A() async {
    final generation = AuthApi.sessionGeneration;
    try {
      final data = await AuthApi.universityPreferenceM27A();
      if (!mounted || generation != AuthApi.sessionGeneration) return;
      final rows = (data['universities'] as List).cast<Map<String,dynamic>>();
      final selected = data['selected_university_id'];
      int current = selected is int && rows.any((u)=>u['id']==selected) ? selected : 0;
      final result = await showDialog<int>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(
        title:const Text('University preference'),
        content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
          const Text('Self-declared university advertising preference. Change or clear it at any time. No proof of attendance is required.'),
          DropdownButton<int>(isExpanded:true,value:current,items:[const DropdownMenuItem(value:0,child:Text('No selection')), ...rows.map((u)=>DropdownMenuItem<int>(value:u['id'] as int,child:Text(u['name'] as String,overflow:TextOverflow.ellipsis)))],onChanged:(v)=>update(()=>current=v??0)),
        ])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,current),child:const Text('Save'))],
      )));
      if (result == null || !mounted || generation != AuthApi.sessionGeneration) return;
      await AuthApi.setUniversityPreferenceM27A(result==0?null:result);
      if (mounted && generation == AuthApi.sessionGeneration) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('University preference saved.')));
    } catch (_) {
      if (mounted && generation == AuthApi.sessionGeneration) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('University selection unavailable. Connect and try again.')));
    }
  }

  Future<void> _edit() async {
    final owner = AuthApi.account?['id'];
    final generation = AuthApi.sessionGeneration;
    final name = TextEditingController(text: _profile.name);
    final institution = TextEditingController(text: _profile.institution);
    final department = TextEditingController(text: _profile.department);
    String level = _profile.level;
    String institutionType = _profile.institutionType;
    Uint8List? photo = _profile.photo;
    final key = GlobalKey<FormState>();
    try {
      await retainedCampusSheet<void>(
        context: context, isScrollControlled: true, showDragHandle: true,
        builder: (sheetContext) => StatefulBuilder(builder: (sheetContext, update) {
          Future<void> choosePhoto() async {
            try {
              final picked = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 512, maxHeight: 512, imageQuality: 75);
              if (picked == null) return;
              if(await picked.length()>1024*1024)throw const FormatException('Photo exceeds 1 MB.');
              final bytes = await boundedImageR123(picked.openRead(),1024*1024);
              if (bytes.lengthInBytes > 1024 * 1024) {
                if (sheetContext.mounted) ScaffoldMessenger.of(sheetContext).showSnackBar(const SnackBar(content: Text('Please choose a smaller photo (under 1 MB).')));
                return;
              }
              if (sheetContext.mounted && ModalRoute.of(sheetContext)?.isCurrent==true) update(() => photo = bytes);
            } catch (_) {
              if (sheetContext.mounted) ScaffoldMessenger.of(sheetContext).showSnackBar(const SnackBar(content: Text('Photo could not be selected. Please try again.')));
            }
          }
          return SafeArea(child: Padding(
            padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(sheetContext).bottom),
            child: ConstrainedBox(constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(sheetContext).height * .88),
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                Padding(padding: const EdgeInsets.fromLTRB(20, 4, 20, 12), child: Row(children: [
                  const Expanded(child: Text('Edit academic profile', style: TextStyle(fontSize: 19, fontWeight: FontWeight.bold))),
                  IconButton(onPressed: () => Navigator.pop(sheetContext), icon: const Icon(Icons.close_rounded)),
                ])),
                Expanded(child: Form(key: key, child: ListView(padding: const EdgeInsets.symmetric(horizontal: 20), children: [
                  Center(child: CircleAvatar(radius: 38, backgroundImage: photo == null ? null : campusPreviewProviderR108(photo!, 256), child: photo == null ? const Icon(Icons.person_rounded, size: 38) : null)),
                  Center(child: Wrap(alignment: WrapAlignment.center, children: [
                    TextButton.icon(onPressed: choosePhoto, icon: const Icon(Icons.add_a_photo_outlined), label: const Text('Choose photo (optional)')),
                    if (photo != null) TextButton(onPressed: () => update(() => photo = null), child: const Text('Remove')),
                  ])),
                  const SizedBox(height: 10),
                  TextFormField(controller: name, maxLength: 60, textCapitalization: TextCapitalization.words, decoration: const InputDecoration(labelText: 'Preferred name (optional)')),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    initialValue: institutionTypes.contains(institutionType) ? institutionType : null,
                    isExpanded: true,
                    decoration: const InputDecoration(labelText: 'Institution type *'),
                    items: institutionTypes.map((type) => DropdownMenuItem(value: type, child: Text(type))).toList(),
                    onChanged: (value) => update(() => institutionType = value ?? ''),
                    validator: (value) => (value ?? '').isEmpty ? 'Select your institution type' : null,
                  ),
                  const SizedBox(height: 12),
                  TextFormField(controller: institution, maxLength: 100, textCapitalization: TextCapitalization.words, decoration: const InputDecoration(labelText: 'Institution *', hintText: 'Your university or polytechnic'), validator: (v) => (v ?? '').trim().isEmpty ? 'Institution is required' : null),
                  const SizedBox(height: 12),
                  TextFormField(controller: department, maxLength: 100, textCapitalization: TextCapitalization.words, decoration: const InputDecoration(labelText: 'Department *', hintText: 'e.g. Computer Science'), validator: (v) => (v ?? '').trim().isEmpty ? 'Department is required' : null),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(initialValue: ['100 Level','200 Level','300 Level','400 Level','500 Level','600 Level','ND 1','ND 2','HND 1','HND 2','Postgraduate','Other'].contains(level) ? level : null,
                    decoration: const InputDecoration(labelText: 'Study level *'),
                    items: ['100 Level','200 Level','300 Level','400 Level','500 Level','600 Level','ND 1','ND 2','HND 1','HND 2','Postgraduate','Other'].map((v) => DropdownMenuItem(value: v, child: Text(v))).toList(),
                    onChanged: (v) => update(() => level = v ?? ''), validator: (v) => (v ?? '').isEmpty ? 'Study level is required' : null),
                  const SizedBox(height: 12),
                  Text('Your profile updates across devices when connected. Your photo stays on this device.', style: TextStyle(color: Theme.of(sheetContext).colorScheme.onSurfaceVariant, fontSize: 12)),
                  const SizedBox(height: 18),
                ]))),
                Padding(padding: const EdgeInsets.fromLTRB(20, 10, 20, 16), child: SizedBox(width: double.infinity, child: FilledButton(
                  onPressed: _saving ? null : () async {
                    if (owner == null || owner != AuthApi.account?['id'] || generation != AuthApi.sessionGeneration || !key.currentState!.validate()) return;
                    update(() => _saving = true);
                    try {
                      final updated = StudentProfile(name: name.text.trim(), institutionType: institutionType, institution: institution.text.trim(), department: department.text.trim(), level: level, photo: photo);
                      await ProfileStorage.save(updated);
                      try { if (generation == AuthApi.sessionGeneration) await CloudSync.synchronize(); }
                      catch (_) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Saved on your device. Connect and use Review profile sync to confirm your profile updates.'))); }
                      if (!mounted || generation != AuthApi.sessionGeneration) return;
                      setState(() => _profile = updated);
                      if (sheetContext.mounted) Navigator.pop(sheetContext);
                    } catch (_) {
                      if (sheetContext.mounted) ScaffoldMessenger.of(sheetContext).showSnackBar(const SnackBar(content: Text('Could not save profile. Please retry.')));
                    } finally { if (mounted) setState(() => _saving = false); }
                  }, child: Text(_saving ? 'Saving...' : 'Save profile'),
                ))),
              ]),
            ),
          ));
        }),
      );
    } finally { name.dispose(); institution.dispose(); department.dispose(); }
  }

  Future<void> _syncMetadataR98() async {
    final owner=AuthApi.account?['id'],epoch=AuthApi.sessionGeneration;
    bool same()=>mounted&&owner!=null&&owner==AuthApi.account?['id']&&epoch==AuthApi.sessionGeneration;
    final choice=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('Sync courses, timetable and tasks'),
      content:const Text('Share only course, timetable and task metadata with your Campus Walk account so you can explicitly sync it on another device. Your notes, PDFs, recall text, private task details and study drafts remain on this device. Changes and deletions may be applied on both devices; competing edits require your review.'),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),TextButton(onPressed:()=>Navigator.pop(ctx,'restart'),child:const Text('Restart server scan')),FilledButton(onPressed:()=>Navigator.pop(ctx,'sync'),child:const Text('Sync now'))]));
    if(!same()||choice==null)return;
    try{
      if(choice=='restart')await AcademicMetadataSyncR98.restartPull();
      final count=await AcademicMetadataSyncR98.sync((kind,id,local,remote) async {
        if(!same())return 'skip';
        final cloud=remote['payload'] as Map;
        String describe(Map? value)=>value==null?'No record':value['is_deleted']==true?'Deleted':kind=='course'?'${value['code']} · ${value['title']} · ${value['units']} units':kind=='task'?'${value['title']} · ${value['kind']} · Due ${value['due_at']} · ${value['done']==true?'Completed':'Pending'}':'${value['manual_course_code']??''} ${value['course_id']??''} · Day ${value['day']} · ${value['start_minute']}–${value['end_minute']} minutes · ${value['venue']??''} · ${value['lecturer']??''}';
        return await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Review competing changes'),content:SingleChildScrollView(child:Text('This device: ${describe(local)}\n\nCampus Walk account: ${remote['deleted']==true?'Deleted':describe(cloud)}')),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,'skip'),child:const Text('Review later')),if(remote['deleted']!=true&&local!=null)TextButton(onPressed:()=>Navigator.pop(ctx,'device'),child:const Text('Keep device change')),if(local?['is_deleted']!=true||remote['deleted']==true)FilledButton(onPressed:()=>Navigator.pop(ctx,'cloud'),child:Text(remote['deleted']==true?'Apply deletion':'Use account version'))]))??'skip';
      });
      if(mounted&&same())ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text('Metadata sync finished. $count records processed.')));
    }catch(_){if(mounted&&same())ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Metadata sync is incomplete. Review conflicts or select sync again. Your local records are retained.')));}
    finally{if(same()){try{await AcademicChange056.refresh(generation:epoch,syncCloud:false);}catch(_){/* Preserve saved outlook. */}}}
  }

  Future<void> _syncNow() async {
    final generation = AuthApi.sessionGeneration;
    final owner = AuthApi.account?['id'];
    bool same() => owner != null && owner == AuthApi.account?['id'] && generation == AuthApi.sessionGeneration;
    try {
      if (!mounted || !same()) return;
      await CloudSync.recoverLegacyRecords();
      if (!mounted || !same()) return;
      setState(() => _profile = ProfileStorage.load());
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Previously synced study records recovered where available.')));
    } catch (_) {
      if (mounted && same()) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Could not finish syncing. Your saved work is safe on this device. Please reconnect and try again.')));
    } finally {if(same()){try{await AcademicChange056.refresh(generation:generation,syncCloud:false);}catch(_){/* Preserve saved outlook. */}}}
  }

  Future<void> _withdrawReferralEarnings(int amount, int minimum, String revision) async {
    final account = AuthApi.account?['id'];
    final generation = AuthApi.sessionGeneration;
    bool same() => account != null && account == AuthApi.account?['id'] && generation == AuthApi.sessionGeneration;
    final rng = Random.secure();
    final bytes = List<int>.generate(16, (_) => rng.nextInt(256));
    bytes[6] = (bytes[6] & 15) | 64;
    bytes[8] = (bytes[8] & 63) | 128;
    final hex = bytes.map((v) => v.toRadixString(16).padLeft(2, '0')).join();
    final key = '${hex.substring(0,8)}-${hex.substring(8,12)}-${hex.substring(12,16)}-${hex.substring(16,20)}-${hex.substring(20)}';
    if (minimum <= 0 || amount < minimum || !same() || !mounted) return;
    bool saving = false;
    bool attempted = false;
    String bankCode = '', accountNumber = '';
    String? error;
    await showDialog<void>(context: context, barrierDismissible: false, builder: (ctx) => PolicyConfirmationM09(revision:revision,canInvalidate:()=>!saving&&!attempted,
      staleChild:AlertDialog(title:const Text('Financial policy changed'),content:const Text('Review current withdrawal terms before submitting. If you previously requested a withdrawal, check its status first.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close'))]),
      child:StatefulBuilder(builder: (ctx, update) => AlertDialog(
      title: const Text('Request referral withdrawal'),
      content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
        Text('Request ₦${(amount / 100).toStringAsFixed(2)}? A request is not an instant bank transfer.'),
        TextField(enabled: !attempted && !saving, keyboardType: TextInputType.number, maxLength: 6, decoration: const InputDecoration(labelText: 'Nigerian bank code'), onChanged: (v) => bankCode = v.trim()),
        TextField(enabled: !attempted && !saving, keyboardType: TextInputType.number, maxLength: 10, decoration: const InputDecoration(labelText: 'Account number'), onChanged: (v) => accountNumber = v.trim()),
        const Text('Use an account you own. The owner will verify the destination before approval.'),
        if (error != null) Text(error!),
      ])),
      actions: [TextButton(onPressed: saving ? null : () => Navigator.pop(ctx), child: const Text('Close')),
        FilledButton(onPressed: saving ? null : () async {
          if (!same()) { Navigator.pop(ctx); return; }
          if (!RegExp(r'^[0-9]{3,6}$').hasMatch(bankCode) || !RegExp(r'^[0-9]{10}$').hasMatch(accountNumber)) { update(() { error = 'Enter a valid bank code and ten-digit account number.'; }); return; }
          update(() { saving = true; attempted = true; error = null; });
          try {
            await AuthApi.requestWithdrawalM01(amount, key, bankCode, accountNumber, policyRevision:revision);
            DashboardSyncM16.invalidate();
            if (ctx.mounted) Navigator.pop(ctx);
            if (mounted && same()) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Withdrawal request recorded. Check your status before retrying.')));
          } catch (_) {
            if (ctx.mounted) update(() { saving = false; error = 'Could not confirm the request. Recheck your status or retry this same request.'; });
          }
        }, child: Text(saving ? 'Submitting…' : 'Confirm request'))],
    ))));
  }

  String _rewardMoney(Object? value)=>value is num?'₦${(value/100).toStringAsFixed(2)}':'Unavailable';
  String _rewardState(Object? value){final text='${value??''}'.replaceAll('_',' ').trim();return text.isEmpty?'Not available':'${text[0].toUpperCase()}${text.substring(1)}';}
  String _rewardDate(BuildContext context,Object? value){final date=DateTime.tryParse('${value??''}')?.toLocal();return date==null?'Date unavailable':MaterialLocalizations.of(context).formatMediumDate(date);}
  Future<void> _copyRewardText(BuildContext context,String value,String label)async{
    if(value.isEmpty)return;await Clipboard.setData(ClipboardData(text:value));
    if(context.mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text('$label copied')));
  }
  Future<void> _inviteFriends() async {
    try {
      final originalAccount = AuthApi.account?['id']?.toString();
      final details = await AuthApi.myInvitation();
      final dashboard = await DashboardSyncM16.load(force: true);
      if (!mounted || originalAccount == null || originalAccount != AuthApi.account?['id']?.toString()) return;
      final revision = dashboard['policy_revision'];
      if(revision is! String)throw StateError('Policy revision unavailable');
      final earnings = dashboard['referrals'] is Map ? Map<String,dynamic>.from(dashboard['referrals']) : <String,dynamic>{};
      final withdrawals = dashboard['withdrawals'] is Map ? Map<String,dynamic>.from(dashboard['withdrawals']) : <String,dynamic>{};
      final available = (withdrawals['available_kobo'] as num?)?.toInt() ?? 0;
      final minimum = (withdrawals['minimum_payout_kobo'] as num?)?.toInt() ?? ((earnings['wallet'] as Map?)?['minimum_payout_kobo'] as num?)?.toInt() ?? 0;
      final personalTerms = earnings['personal_terms'] as Map?;
      final code = (details['code'] ?? '').toString();
      final link = (details['link'] ?? '').toString();
      await Navigator.of(context).push(MaterialPageRoute<void>(builder: (dialogContext) => PolicyConfirmationM09(revision:revision,
        onChanged:(){if(dialogContext.mounted&&ModalRoute.of(dialogContext)?.isCurrent==true){Navigator.pop(dialogContext);if(mounted)_inviteFriends();}},
        staleChild:Scaffold(appBar:AppBar(title:const Text('Refer & Earn')),body:Center(child:FilledButton(onPressed:(){Navigator.pop(dialogContext);if(mounted)_inviteFriends();},child:const Text('View current terms')))),
        child:Scaffold(
        appBar:AppBar(title:const Text('Refer & Earn')),
        body:StudyPageM08(children:[
          StudyHeroM08(title:_rewardMoney(withdrawals['available_kobo']),subtitle:'Verified available withdrawal balance · ${earnings['mode']=='disabled'?'Cash rewards currently inactive':'Cash rewards follow the published eligibility rules'}',icon:Icons.account_balance_wallet_outlined,eyebrow:'REFER & EARN'),
          StudyPanelM08(title:'Your reward overview',icon:Icons.insights_outlined,children:[
            ListTile(contentPadding:EdgeInsets.zero,title:const Text('Pending settlement'),trailing:Text(_rewardMoney(withdrawals['pending_kobo']))),
            ListTile(contentPadding:EdgeInsets.zero,title:const Text('Paid withdrawals'),trailing:Text(_rewardMoney(withdrawals['paid_kobo']))),
            ListTile(contentPadding:EdgeInsets.zero,title:const Text('Invitations attributed'),trailing:Text('${details['invitation_count']??'Unavailable'}')),
            if(minimum>0)StudyProgressM08(value:available,target:minimum,label:'${_rewardMoney(available)} of ${_rewardMoney(minimum)} withdrawal minimum')else const Text('Withdrawal minimum unavailable.'),
            if(withdrawals['new_policy_hold']==true)const StudyNoticeM08(message:'New withdrawals are paused until the current policy is synchronized.'),
            if(earnings['withdrawals_enabled']!=true)const StudyNoticeM08(message:'Withdrawals are not enabled yet.'),
            if((withdrawals['paid_recovery_kobo'] as num? ?? 0)>0)StudyNoticeM08(message:'Refund recovery hold: ${_rewardMoney(withdrawals['paid_recovery_kobo'])}. Future eligible earnings first offset this amount.'),
            if((withdrawals['reservation_shortfall_kobo'] as num? ?? 0)>0)const StudyNoticeM08(message:'A pending withdrawal needs review because available funds changed.'),
            if(withdrawals['enabled']==true&&minimum>0&&available>=minimum)FilledButton.icon(onPressed:(){Navigator.pop(dialogContext);if(mounted&&originalAccount==AuthApi.account?['id']?.toString())_withdrawReferralEarnings(available,minimum,revision);},icon:const Icon(Icons.payments_outlined),label:const Text('Request withdrawal')),
          ]),
          StudyPanelM08(title:'Invite your classmates',icon:Icons.person_add_alt_1_outlined,children:[
            const Text('Share Campus Walk with classmates. Rewards require verified qualifying payments and owner activation.'),
            SelectableText(code.isEmpty?'Invitation code unavailable':code,style:Theme.of(dialogContext).textTheme.headlineSmall),
            SelectableText(link),
            if(link.isNotEmpty&&Uri.tryParse(link)?.scheme!='https')const StudyNoticeM08(message:'This is a local or unsecured development invitation. Share only the verified public HTTPS link when it becomes available.'),
            Wrap(spacing:8,runSpacing:8,children:[
              OutlinedButton.icon(onPressed:code.isEmpty?null:()=>_copyRewardText(dialogContext,code,'Code'),icon:const Icon(Icons.copy_outlined),label:const Text('Copy code')),
              OutlinedButton.icon(onPressed:link.isEmpty?null:()=>_copyRewardText(dialogContext,link,'Link'),icon:const Icon(Icons.link),label:const Text('Copy link')),
            ]),
            FilledButton.icon(onPressed:link.isEmpty?null:()=>_copyRewardText(dialogContext,'Join me on Campus Walk — your walkway to success. $link','Invitation message'),icon:const Icon(Icons.share_outlined),label:const Text('Copy invitation to share')),
          ]),
          StudyPanelM08(title:'Reward terms',icon:Icons.rule_outlined,children:[
            Text(earnings['mode']=='disabled'?'Cash programme inactive':'Cash programme active, subject to qualification'),
            if(personalTerms!=null)...[
              Text('${_rewardState(personalTerms['kind'])} · maximum ${_rewardMoney(personalTerms['maximum_kobo'])} for new qualifying referrals'),
              for(final item in (personalTerms['configured_schedule_kobo'] as List? ?? const []).asMap().entries)ListTile(contentPadding:EdgeInsets.zero,title:Text('Qualifying payment ${item.key+1}'),trailing:Text(_rewardMoney(item.value))),
              if(personalTerms['ambassador_activation_pending']==true)const Text('Enhanced ambassador commission policy not activated for new referrals.'),
              const Text('Existing referrals retain their originally bound terms.'),
            ],
            for(final balance in (earnings['balances'] as List? ?? const []).whereType<Map>())ListTile(contentPadding:EdgeInsets.zero,title:Text(_rewardState(balance['state'])),trailing:Text(_rewardMoney(balance['amount_kobo']))),
          ]),
          StudyPanelM08(title:'Withdrawal history',icon:Icons.history,children:[
            if((withdrawals['requests'] as List? ?? const []).isEmpty)const Text('No withdrawal requests yet.'),
            for(final row in (withdrawals['requests'] as List? ?? const []).whereType<Map>())ListTile(contentPadding:EdgeInsets.zero,title:Text(_rewardMoney(row['amount_kobo'])),subtitle:Text('${_rewardState(row['state'])} · ${_rewardDate(dialogContext,row['created_at'])}')),
          ]),
          OutlinedButton(onPressed:()=>Navigator.pop(dialogContext),child:const Text('Done')),
        ]),
      ))));
    } catch (_) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Connect to the internet to view your invitation link.')));
    }
  }

  Future<void> _changePassword() async {
    final current = TextEditingController();
    final next = TextEditingController();
    final confirmation = TextEditingController();
    try {
      if (!mounted) return;
      bool saving = false;
      String? error;
      await retainedCampusDialog<void>(context: context, builder: (dialogContext) => StatefulBuilder(
        builder: (dialogContext, update) {
          return AlertDialog(
            title: const Text('Change password'),
            content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
              const Text('Choose a strong password. You will need your current password to make this change.'),
              TextField(controller: current, obscureText: true, decoration: const InputDecoration(labelText: 'Current password')),
              TextField(controller: next, obscureText: true, decoration: const InputDecoration(labelText: 'New password')),
              TextField(controller: confirmation, obscureText: true, decoration: const InputDecoration(labelText: 'Confirm new password')),
              if (error != null) Text(error!, style: TextStyle(color: Theme.of(dialogContext).colorScheme.error)),
            ])),
            actions: [
              TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('Cancel')),
              FilledButton(onPressed: saving ? null : () async {
                if (next.text != confirmation.text) { update(() => error = 'New passwords do not match.'); return; }
                update(() { saving = true; error = null; });
                try {
                  await AuthApi.changePassword(current.text, next.text);
                  if (dialogContext.mounted) Navigator.pop(dialogContext);
                  if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Password changed successfully.')));
                } catch (e) {
                  if (dialogContext.mounted) update(() => error = e.toString().replaceFirst('Exception: ', ''));
                } finally {
                  if (dialogContext.mounted) update(() => saving = false);
                }
              }, child: Text(saving ? 'Saving…' : 'Change password')),
            ],
          );
        },
      ));
    } finally {
      current.dispose(); next.dispose(); confirmation.dispose();
    }
  }

  Future<void> _confirmLogout() async {
    final confirmed = await showDialog<bool>(context: context, builder: (dialogContext) => AlertDialog(
      title: const Text('Log out of Campus Walk?'),
      content: const Column(mainAxisSize: MainAxisSize.min, children: [Text('You can log back in with your email and password. Your saved academic data will not be deleted.')]),
      actions: [TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('Log out'))],
    ));
    if (confirmed == true) await widget.onLogout();
  }

  Future<void> _notificationPreferences() async {
    final previous = AcademicNotifications.enabled;
    final enabled = await showDialog<bool>(context: context, builder: (dialogContext) => AlertDialog(
      title: const Text('Gentle reminders'),
      content: Column(mainAxisSize: MainAxisSize.min, children: [Text(previous
        ? 'Reminders are on. Turn them off? You can re-enable them anytime.'
        : 'Enable local lecture, deadline and study reminders? Alerts are limited to daytime hours and can work offline.')]),
      actions: [
        TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(dialogContext, !previous),
          child: Text(previous ? 'Turn off' : 'Enable reminders')),
      ],
    ));
    if (enabled == null) return;
    await AcademicNotifications.setEnabled(enabled);
    if (mounted) setState(() {});
  }

  Future<void> _openSupport() async {
    await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const SupportChatR182()));
  }
  void _appearance() {
    showModalBottomSheet<void>(context: context, showDragHandle: true, builder: (sheetContext) => SafeArea(child: Column(mainAxisSize: MainAxisSize.min, children: [
      for (final option in const [CampusAppearance.system, CampusAppearance.light, CampusAppearance.dark, CampusAppearance.nightComfort])
        ListTile(title: Text(switch(option) {CampusAppearance.system => 'Follow device', CampusAppearance.light => 'Light', CampusAppearance.dark => 'Dark', CampusAppearance.nightComfort => 'Night Comfort'}),
          trailing: widget.appearance == option ? Icon(Icons.check_circle, color: _accent) : null,
          onTap: () {widget.onAppearanceChanged(option); Navigator.pop(sheetContext);}),
      const SizedBox(height: 12),
    ])));
  }

  Widget _setting(IconData icon, String label, String detail, VoidCallback onTap) => Column(
    crossAxisAlignment: CrossAxisAlignment.end, children: [
      ListTile(leading: Icon(icon, color: _accent), title: Text(label), subtitle: Text(detail, style: TextStyle(fontSize: 12, color: _muted)),
        trailing: const Icon(Icons.chevron_right_rounded), onTap: onTap),
    ],
  );
  Future<void> _staffInvitationR178() async {
    final epoch=AuthApi.sessionGeneration;
    try {
      await AuthApi.ensureOnline();
      final result=await AuthApi.staffInvitationR178();
      if(!mounted || epoch!=AuthApi.sessionGeneration)return;
      final invite=result['invitation'];
      if(invite is! Map || invite['revision'] is! int){ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('No pending staff invitation.')));return;}
      final response=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Staff invitation'),content:Text('Proposed roles: ${invite['bundles']}\nExpires: ${invite['expires_at']}\nAcceptance records your response only. Staff access is not enabled.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Later')),TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Decline')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Accept'))]));
      if(response==null || !mounted || epoch!=AuthApi.sessionGeneration)return;
      await AuthApi.respondStaffInvitationR178(invite['revision'] as int,response);
      if(mounted && epoch==AuthApi.sessionGeneration)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Response recorded. Staff access remains disabled.')));
    } catch (_) {if(mounted && epoch==AuthApi.sessionGeneration)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Invitation unavailable. Connect and try again.')));}
  }
  Widget _sectionHeading(IconData icon, String title) => ListTile(
    leading: Icon(icon, color: Theme.of(context).colorScheme.primary),
    title: Text(title, style: Theme.of(context).textTheme.titleMedium),
  );
  @override
  Widget build(BuildContext context) => ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(context,revision,child)=>_buildProfile(context));
  Widget _buildProfile(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(appBar: AppBar(title: const Text('My Profile')),
      body: SafeArea(child: Center(child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 760),
        child: ListView(padding: const EdgeInsets.all(18), children: [
          Card(child: Padding(padding: const EdgeInsets.all(18), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [CircleAvatar(radius: 32, backgroundImage: _profile.photo == null ? null : campusPreviewProviderR108(_profile.photo!, 256),
              child: _profile.photo == null ? const Icon(Icons.person_rounded, size: 30) : null), const SizedBox(width: 14),
              Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(_profile.name.isEmpty ? 'Your study space' : _profile.name, style: theme.textTheme.titleLarge),
                const SizedBox(height: 5),
                Text(_profile.complete ? '${_profile.department} · ${_profile.level}' : 'Make Campus Walk yours in under a minute', style: TextStyle(color: _muted)),
                if (_profile.institution.isNotEmpty) Text(_profile.institution, style: TextStyle(color: _muted, fontSize: 12)),
              ])),
            ]), const SizedBox(height: 14),
            Text(_profile.complete ? 'Academic profile complete' : 'Complete your academic profile when you are ready', style: TextStyle(color: _accent, fontWeight: FontWeight.w600)),
            const SizedBox(height: 12),
            SizedBox(width: double.infinity, child: FilledButton.icon(onPressed: _edit, icon: const Icon(Icons.edit_outlined), label: Text(_profile.complete ? 'Edit profile' : 'Set up profile'))),
          ]))),
          const SizedBox(height: 14),
          Card(child: Column(children: [
            _sectionHeading(Icons.school_outlined, 'Academic information'),
            _setting(Icons.apartment_outlined, 'Institution type', _profile.institutionType.isEmpty ? 'Not set' : _profile.institutionType, _edit),
            _setting(Icons.school_outlined, 'Institution', _profile.institution.isEmpty ? 'Not set' : _profile.institution, _edit),
            _setting(Icons.school_outlined, 'University advertising preference', 'Choose or change', _universityPreferenceM27A),
            _setting(Icons.account_tree_outlined, 'Department', _profile.department.isEmpty ? 'Required for completed setup' : _profile.department, _edit),
            _setting(Icons.layers_outlined, 'Study level', _profile.level.isEmpty ? 'Not set' : _profile.level, _edit),
          ])),
          const SizedBox(height: 14),
          Card(child: Column(children: [
            _sectionHeading(Icons.workspace_premium_outlined, 'Subscription & access'),
            _setting(Icons.workspace_premium_outlined, 'Campus Walk Plus', AuthApi.onlineSessionVerified && _policyCurrent ? Subscription055i.prices(AuthApi.account) : 'Connect to verify subscription',
              () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const Subscription055iScreen()))),
            _setting(Icons.card_giftcard_rounded, 'Invite Friends', 'Your personal code and invitation link', _inviteFriends),
          ])),
          const SizedBox(height: 14),
          Card(child: Column(children: [
            _sectionHeading(Icons.groups_outlined, 'Community'),
            _setting(Icons.badge_outlined, 'Staff invitation', 'Check or respond to an invitation', _staffInvitationR178),
            const CampusTelegram056(),
            if (AuthApi.canOpenCommunityAmbassadorProgramme) _setting(Icons.groups_outlined, 'Community ambassador programme', 'Free voluntary membership', () {if(AuthApi.canOpenCommunityAmbassadorProgramme)Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const CommunityAmbassadorM48AScreen()));}),
            if (AuthApi.canOpenAmbassadorCentre) _setting(Icons.badge_outlined, 'Ambassador Centre', 'Your appointment, performance and earnings', () {if(AuthApi.canOpenAmbassadorCentre)Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const AmbassadorM16Screen()));}),
          ])),
          if(widget.active)const SponsorPlacementR70(placement:'profile_overview'),
          const SizedBox(height: 14),
          Card(child: Column(children: [
            _sectionHeading(Icons.tune_rounded, 'Preferences'),
            _setting(Icons.palette_outlined, 'Appearance', 'Light, Dark, Night Comfort, Follow device', _appearance),
            _setting(Icons.notifications_none_rounded, 'Reminders',
              AcademicNotifications.enabled ? 'Gentle reminders enabled' : 'Off · tap to enable', _notificationPreferences),
            if (AuthApi.account?['cwic_available'] == true) _setting(Icons.notifications_active_outlined, 'Campus notifications', 'Inbox, remote reminders and quiet hours', () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const LocalInbox053Screen()))),
          ])),
          const SizedBox(height: 14),
          Card(child: Column(children: [
            _sectionHeading(Icons.shield_outlined, 'Security'),
            if(CampusTrust.localBiometrics || CampusTrust.enabled) _setting(Icons.security, 'Account security', 'Devices, linked accounts and biometric unlock', () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const TrustSettings052()))),
            _setting(Icons.lock_outline_rounded, 'Change Password', 'Secure your Campus Walk account', _changePassword),
          ])),
          const SizedBox(height: 14),
          Card(child: Column(children: [
            _sectionHeading(Icons.privacy_tip_outlined, 'Privacy & backups'),
            _setting(Icons.privacy_tip_outlined, 'Privacy and rights', 'Data access, deletion requests and appeals', () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const CampusPrivacy054()))),
            _setting(Icons.save_outlined, 'Manual encrypted backup', 'Export or restore local academic records', () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const ManualBackup051Screen()))),
            _setting(Icons.sync_outlined, 'Review profile sync', 'Compare this device and server before resolving differences', _reviewProfileSyncR96),
            if(AccountScope.active) _setting(Icons.sync_outlined, 'Automatic progress sync', ProfileStorage.progressSyncConsentR215(AccountScope.id).isOdd?'On · daily counts only · tap to turn off':'Off · tap to allow daily counts only', _progressSyncConsentR215),
            _setting(Icons.sync, 'Sync courses, timetable and tasks', 'Explicit metadata sync · review competing changes', _syncMetadataR98),
            if(AuthApi.hasAcademicIntelligence && AuthApi.remoteFeatureEnabled('academic_coach')) _setting(Icons.sync_alt, 'Academic Brain sync', 'Explicitly review prerequisite links, availability and coaching trials', () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const BrainSyncR105()))),
            _setting(Icons.cloud_download_outlined, 'Recover previous cloud records', 'Explicit recovery only · no automatic study record upload', _syncNow),
          ])),
          const SizedBox(height: 14),
          Card(child: Column(children: [
            _sectionHeading(Icons.help_outline_rounded, 'Support'),
            _setting(Icons.help_outline_rounded, 'Chat Support', 'Free account help and human assistance', _openSupport),
            const Divider(),
            ListTile(leading: Icon(Icons.logout_rounded, color: Theme.of(context).colorScheme.error), title: Text('Log out', style: TextStyle(fontWeight: FontWeight.w700, color: Theme.of(context).colorScheme.error)), subtitle: const Text('Sign out of this account'), onTap: _confirmLogout),
          ])),
          const SizedBox(height: 16),
          Center(child: Text('Private by default · Profile setup is optional to start studying', textAlign: TextAlign.center, style: TextStyle(color: _muted, fontSize: 12))),
          const SizedBox(height: 20),
        ]),
      ))),
    );
  }
}
