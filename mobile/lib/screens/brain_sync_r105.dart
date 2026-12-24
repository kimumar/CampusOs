import '../services/lesson_notes_storage.dart';
import 'dart:convert';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'package:flutter/material.dart';
import '../services/account_scope.dart';
import '../services/auth_api.dart';
import '../services/academic_m02_storage.dart';
import '../services/private_recovery_r123.dart';
import '../services/saved_plan_metadata_r123.dart';
import '../services/academic_horizon_r103.dart';
import '../services/academic_change056.dart';
import '../services/academic_notifications.dart';
import '../widgets/feature_help_m01.dart';
import '../widgets/study_visual_m08.dart';

/// No automatic cloud sync: each category requires a separate student decision.
/// Only confirmed topic links, numeric availability and intervention summaries.
class BrainSyncR105 extends StatefulWidget {
  const BrainSyncR105({super.key});
  @override State<BrainSyncR105> createState()=>_BrainSyncR105State();
}
class _BrainSyncR105State extends State<BrainSyncR105> {
  static const slots={'brain_links':'Confirmed prerequisites','brain_horizon_settings_r91':'Planning availability','brain_interventions_r90':'Coaching trial summaries','coach_settings':'Study planning preferences','notification_preferences':'Reminder preferences',SavedPlanMetadataR123.slot:'Saved schedule snapshot'};
  final epoch=AuthApi.sessionGeneration;
  final owner=AccountScope.active?AccountScope.id:'';
  bool busy=false;
  String? notice;
  bool get current=>mounted&&AccountScope.active&&AccountScope.id==owner&&epoch==AuthApi.sessionGeneration&&AuthApi.onlineAcademicTools&&AuthApi.remoteFeatureEnabled('academic_coach');
  void check(){if(!current)throw StateError('Account or access changed.');}
  Map<String,dynamic> empty(String slot)=>slot=='notification_preferences'?{'adaptive':true,'gentle':true,'quiet_start':1380,'quiet_end':420}:slot=='brain_links'?{'links':<dynamic>[]}:
    slot=='brain_horizon_settings_r91'?{'overrides':<String,dynamic>{}}:(slot=='coach_settings'||slot==SavedPlanMetadataR123.slot)?<String,dynamic>{}:{'entries':<dynamic>[]};
  String describe(String slot, Map<String,dynamic>? value){
    if(value==null)return 'No account copy yet.';
    if(slot==SavedPlanMetadataR123.slot)return value.isEmpty?'No saved schedule.':'Snapshot ${value['generated_at']} · advisory only\n${(value['days'] as List).map((r)=>'${r['date']} · ${r['capacity_minutes']} min capacity\n${(r['blocks'] as List).map((b)=>'${clock(b['start_minute'])}–${clock(b['end_minute'])}').join(', ')}').join('\n')}';
    if(slot=='brain_links')return (value['links'] as List? ?? []).map((r)=>'${r['from']} → ${r['to']}').join('\n');
    if(slot=='brain_horizon_settings_r91')return (value['overrides'] as Map? ?? {}).entries.map((e)=>'${e.key}: ${e.value} minutes').join('\n');
    if(slot=='coach_settings'||slot=='notification_preferences')return value.entries.map((e)=>'${e.key}: ${e.value??"None"}').join('\n');
    return (value['entries'] as List? ?? []).map((r)=>'${r['course_id']} · ${r['minutes']} min · ${r['status']} · ${r['created_at']} · observed ${r['observed_minutes']??'pending'} min').join('\n');
  }
  String shown(String slot,Map<String,dynamic>? value){final text=describe(slot,value);return text.isEmpty?'Empty category':text;}
  String clock(Object? value){final m=value as int;return '${(m~/60).toString().padLeft(2,'0')}:${(m%60).toString().padLeft(2,'0')}';}
  Future<void> preparePlan() async {
    if(busy||!current)return;
    setState(()=>busy=true);
    try{
      final plan=await AcademicM02Storage.read(AcademicHorizonR103.record,epoch);check();
      if(plan.isEmpty)throw StateError('Save a study outlook first.');
      final prior=await AcademicM02Storage.read(SavedPlanMetadataR123.slot,epoch);check();
      final projected=SavedPlanMetadataR123.project(plan);
      if(!mounted)return;check();final approved=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Prepare a schedule-only copy?'),content:SingleChildScrollView(child:Text('This replaces the separate device snapshot, not your active plan. No titles, tasks, notes or completions are included. No upload happens yet.\n${describe(SavedPlanMetadataR123.slot,projected)}')),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Prepare'))]));
      check();if(approved!=true)return;
      final latest=await AcademicM02Storage.read(AcademicHorizonR103.record,epoch);check();
      if(jsonEncode(latest)!=jsonEncode(plan)||!await AcademicM02Storage.replaceIfCurrent(SavedPlanMetadataR123.slot,prior,projected,epoch,allowAbsent:true,guard:()=>current&&jsonEncode(AcademicM02Storage.cached(AcademicHorizonR103.record,epoch))==jsonEncode(plan)))throw StateError('Schedule changed. Review again.');
      check();setState(()=>notice='Schedule-only device copy prepared. Review and sync separately.');
    }catch(_){if(current)setState(()=>notice='Save a valid study outlook first, or review the latest device copy.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> syncPrivateDeletion()async{
    if(busy||!current)return;
    setState((){busy=true;notice=null;});
    try{
      await AuthApi.ensureOnline();check();
      final generation=AccountScope.generation,slot=PrivateRecoveryR123.privateSyncSlot;
      final local=await PrivateRecoveryR123.readPortable(owner,generation);check();
      final value=PrivateRecoveryR123.privateSyncValue(local);
      final first=await AuthApi.brainSyncR105(slot,'pull');check();
      final rev=first['revision'],digest=first['digest'],raw=first['value'];
      if(first['slot']!=slot||rev is! int||rev<0||(rev==0&&(digest!=null||raw!=null))||(rev>0&&(digest is! String||!RegExp(r'^[0-9a-f]{64}$').hasMatch(digest)||raw is! Map)))throw StateError('Invalid account deletion history');
      final remote=raw is Map?Map<String,dynamic>.from(raw):<String,dynamic>{'record_digests':<String>[]};
      final vacant=await PrivateRecoveryR123.emptyRevisionStore(owner,generation);check();
      final combined=PrivateRecoveryR123.mergePrivateSync(local,remote,emptyRevision:vacant);
      final proposed=PrivateRecoveryR123.privateSyncValue(combined);
      if(!mounted)return;check();final approved=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Synchronize private deletion protection?'),content:Text('Only account-scoped deletion digests and a clear epoch are exchanged, never note text, original files, recall answers or scores. Matching deleted records become unavailable on this device. This retains both copies of deletion evidence. Device: ${(value['record_digests'] as List).length}; account: ${(remote['record_digests'] as List).length}; combined: ${(proposed['record_digests'] as List).length}. Divergent clear epochs require assisted review.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Synchronize'))]));
      check();if(approved!=true)return;
      await PrivateRecoveryR123.serial(()async{
        check();if(!PrivateRecoveryR123.same(local,await PrivateRecoveryR123.readPortable(owner,generation)))throw StateError('Device deletion evidence changed; review again');check();
        final latest=await AuthApi.brainSyncR105(slot,'pull');check();
        if(!PrivateRecoveryR123.same(first,latest))throw StateError('Account deletion history changed; review again');
        // Validate local clear authority again before any write. A new local
        // revision record cannot silently inherit an unobserved clear epoch.
        final freshVacant=await PrivateRecoveryR123.emptyRevisionStore(owner,generation);check();
        final next=PrivateRecoveryR123.mergePrivateSync(local,remote,emptyRevision:freshVacant);
        if(!PrivateRecoveryR123.same(combined,next))throw StateError('Device history changed; review again');
        final saved=await AuthApi.brainSyncR105(slot,'push',value:proposed,revision:rev,digest:digest as String?);check();
        if(saved['state']!='accepted'||saved['slot']!=slot||saved['value'] is! Map||!PrivateRecoveryR123.same(saved['value'] as Map,proposed))throw StateError('Account deletion history changed; review again');
        if(!PrivateRecoveryR123.same(local,await PrivateRecoveryR123.readPortable(owner,generation)))throw StateError('Device deletion evidence changed; review again');check();
        if(!PrivateRecoveryR123.same(local,next))await PrivateRecoveryR123.writePortable(owner,generation,next);check();await PrivateRecoveryR123.purgeRecallWitnessesLocked(owner,generation);check();
      });
      check();await LessonNotesStorage.purgeWitnessed(owner,generation);check();setState(()=>notice='Deletion protection synchronized. Original private content was not uploaded.');
    }catch(_){if(current)setState(()=>notice='Deletion sync not confirmed. Divergent clear epochs, stale evidence or capacity limits require assisted review; no private text was uploaded.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> sync(String slot) async {
    if(busy||!current)return;
    setState((){busy=true;notice=null;});
    try {
      await AuthApi.ensureOnline();check();
      Future<Map<String,dynamic>> device() async {
        if(slot!='notification_preferences')return AcademicM02Storage.read(slot,epoch);
        await AcademicNotifications.initialize();check();return AcademicNotifications.sharedPreferences();
      }
      final prior=await device();check();
      final local=prior.isEmpty?empty(slot):prior;
      final response=await AuthApi.brainSyncR105(slot,'pull');check();
      if(response['slot']!=slot||response['revision'] is! int)throw StateError('Invalid account response');
      final revision=response['revision'] as int,digest=response['digest'];
      final raw=response['value'];
      if(revision<0||(revision==0&&(raw!=null||digest!=null))||(revision>0&&(raw is! Map||digest is! String)))throw StateError('Invalid account revision');
      final cloud=raw is Map?Map<String,dynamic>.from(raw):null;
      final deletionAware={'brain_links','brain_interventions_r90'}.contains(slot);
      final syncWitnesses=response['deletion_witnesses']??<String>[];
      final box=await Hive.openBox<dynamic>('campus_metadata_sync_r98');check();
      final witnessKey='$owner::brain_witness_r119::$slot';
      Future<void> witness(int rev,Object? hash) async {
        check();final old=box.get(witnessKey);
        if(rev<0||(rev==0&&hash!=null)||(rev>0&&(hash is! String||!RegExp(r'^[0-9a-f]{64}$').hasMatch(hash))))throw StateError('Invalid category witness');
        if(old is Map && (rev<(old['revision'] as int)||(rev==old['revision']&&hash!=old['digest'])))throw StateError('Account category history requires assisted review');
        await box.put(witnessKey,{'revision':rev,'digest':hash});check();
      }
      await witness(revision,digest);
      if(!mounted)return;check();final action=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(title:Text('Review ${slots[slot]}'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[const Text('This selected category only. Sending replaces the account copy; restoring replaces this device category. Neither changes your original assessment scores or rewards. Deletion digests for the selected category are included.'),const SizedBox(height:12),Text('This device',style:Theme.of(ctx).textTheme.titleSmall),SelectableText(shown(slot,local)),const Divider(),Text('Account copy · revision $revision',style:Theme.of(ctx).textTheme.titleSmall),SelectableText(shown(slot,cloud))])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),if(cloud!=null)TextButton(onPressed:()=>Navigator.pop(ctx,'restore'),child:const Text('Use account copy')),FilledButton(onPressed:()=>Navigator.pop(ctx,'publish'),child:const Text('Send device copy')),if(cloud!=null)TextButton(onPressed:()=>Navigator.pop(ctx,'clear'),child:const Text('Clear account copy'))]));
      check();if(action==null)return;
      if(jsonEncode(await device())!=jsonEncode(prior))throw StateError('Device category changed. Review again.');
      check();
      if(action=='restore'&&cloud!=null){
        final latest=await AuthApi.brainSyncR105(slot,'pull');check();
        if(latest['revision']!=revision||latest['digest']!=digest||jsonEncode(latest['deletion_witnesses']??[])!=jsonEncode(syncWitnesses)||jsonEncode(latest['value'])!=jsonEncode(raw))throw StateError('Account category changed. Review again.');
        final generation=AccountScope.generation;final fenced=await PrivateRecoveryR123.revisionFenced(owner,generation,slot);check();
        if(!deletionAware&&fenced&&jsonEncode(local)!=jsonEncode(cloud)){setState(()=>notice='A local deletion or correction is protected. Review the device copy and send it instead of restoring older observations.');return;}
        if(slot=='notification_preferences'){await AcademicNotifications.restorePreferences(cloud,epoch);}
        else if(deletionAware){if(!await AcademicM02Storage.restoreBrainSnapshot(slot,prior,cloud,syncWitnesses,epoch,guard:()=>current))throw StateError('Device category changed. Review again.');}
        else if(!await AcademicM02Storage.replaceIfCurrent(slot,prior,cloud,epoch,allowAbsent:true))throw StateError('Device category changed. Review again.');
        check();await AcademicChange056.refresh(generation:epoch,syncCloud:false);check();
        setState(()=>notice='Account category restored on this device.');return;
      }
      if(action=='clear'){
        if(!mounted)return;check();final approved=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Clear account copy?'),content:const Text('The account category will become empty. Your local copy stays on this device. Another device must explicitly restore the empty category. This is not account deletion.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Clear'))]));
        check();if(approved!=true)return;
      }
      final portable=deletionAware?await PrivateRecoveryR123.readPortable(owner,AccountScope.generation):<String,dynamic>{};check();
      final supplied=deletionAware?PrivateRecoveryR123.syncWitnesses(owner,slot,portable):<String>[];
      if(jsonEncode(await device())!=jsonEncode(prior))throw StateError('Device category changed. Review again.');check();
      final sent=await AuthApi.brainSyncR105(slot,'push',value:action=='clear'?empty(slot):local,revision:revision,digest:digest as String?,deletionWitnesses:supplied);check();
      if(sent['slot']!=slot||sent['state']!='accepted'||sent['revision'] is! int)throw StateError('Account category changed. Review again.');
      await witness(sent['revision'] as int,sent['digest']);
      if(action=='publish'&&deletionAware){
        final result=sent['value'];if(result is! Map||!await AcademicM02Storage.restoreBrainSnapshot(slot,prior,result,sent['deletion_witnesses']??<String>[],epoch,guard:()=>current))throw StateError('Account snapshot saved; review local category again.');
      }
      setState(()=>notice=action=='clear'?'Account copy cleared; device copy retained.':'Selected device category saved to your account.');
    }catch(_){if(current)setState(()=>notice='Sync not confirmed. Review the latest account and device copies before retrying.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context)=>ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(ctx,rev,child)=>Scaffold(appBar:AppBar(title:const Text('Academic Brain sync')),body:!current?const Center(child:Text('Verified online academic access required.')):StudyPageM08(children:[const StudyHeroM08(title:'Your academic preferences',subtitle:'Choose what to share across devices. Original notes, files, recall text and conversation history stay private.',icon:Icons.sync_outlined,eyebrow:'EXPLICIT ACCOUNT SYNC'),const Align(alignment:Alignment.centerRight,child:FeatureHelpM01(feature:'Academic Brain sync',steps:['Choose one category. Prerequisite labels may contain topic names.','Review both copies and choose a direction.','Repeat on your other device; competing changes require review.'])),if(busy)const LinearProgressIndicator(),if(notice!=null)StudyNoticeM08(message:notice!),StudyPanelM08(title:'Private deletion protection',icon:Icons.lock_outline,children:[const Text('Explicitly exchange opaque deletion evidence and compatible revision clear epochs. No private academic contents are uploaded.'),OutlinedButton(onPressed:busy?null:syncPrivateDeletion,child:const Text('Review deletion sync'))]),for(final e in slots.entries)StudyPanelM08(title:e.value,icon:Icons.account_tree_outlined,children:[Text(e.key=='brain_links'?'Confirmed topic names and prerequisite relationships.':e.key=='brain_horizon_settings_r91'?'Selected date and available minutes only.':e.key=='coach_settings'?'Study minutes and time windows only; generate plans locally.':e.key=='notification_preferences'?'Quiet hours and reminder preferences only. Device permission remains local.':e.key==SavedPlanMetadataR123.slot?'Prepare or restore a separate advisory schedule. No active plan, task association or completion is changed.':'Course identifiers, trial duration, recorded minute totals and feedback state; not study contents.'),if(e.key==SavedPlanMetadataR123.slot)OutlinedButton(onPressed:busy?null:preparePlan,child:const Text('Prepare schedule-only device copy')),OutlinedButton(onPressed:busy?null:()=>sync(e.key),child:const Text('Review and sync'))])])));
}
