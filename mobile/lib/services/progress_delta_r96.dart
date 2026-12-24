import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'account_scope.dart';
import 'auth_api.dart';
import 'profile_storage.dart';
import 'study_mission_storage.dart';

/// Only anonymous aggregate counts and opaque revisions. Never copies study
/// records, local completions, personal notes, photos or files to/from server.
class ProgressDeltaR96 {
  static int? _generation;
  static DateTime? _checked;
  static final ValueNotifier<bool> conflictChanges = ValueNotifier<bool>(false);
  static bool get conflict => conflictChanges.value;
  static set conflict(bool value) { conflictChanges.value=value; }
  static bool get hasConflict => _generation==AuthApi.sessionGeneration && conflict;
  static bool resolving = false;
  static void stop() { _generation=null; _checked=null; conflict=false; }
  static void _scope(String owner,int epoch) {
    if (AccountScope.id != owner || AuthApi.sessionGeneration != epoch || !AuthApi.hasAcademicIntelligence) {
      throw StateError('Academic access changed');
    }
  }
  static Map<String,dynamic> _map(Object? value) => value is Map ? Map<String,dynamic>.from(value) : {};
  static Map<String,Map<String,dynamic>> _rows(Object? value) =>
    _map(value).map((key,value)=>MapEntry(key,_map(value)));
  static bool _date(String value) => RegExp(r'^\d{4}-\d{2}-\d{2}$').hasMatch(value) && DateTime.tryParse(value)!=null;
  static Map<String,dynamic>? counts(Object? value) {
    if (value is! Map || value['assigned'] is! int || value['completed'] is! int) return null;
    final a=value['assigned'] as int,c=value['completed'] as int;
    if(c<0 || a<c || a>3)return null;
    return {'assigned':a,'completed':c};
  }
  static bool same(Object? a,Object? b) {
    final x=counts(a),y=counts(b);
    return x!=null && y!=null && x['assigned']==y['assigned'] && x['completed']==y['completed'];
  }
  static Map<String,dynamic> _record(Object? raw,String expected) {
    final row=_map(raw),revision=row['revision'];
    if(row['date']!=expected || !_date(expected) || row['deleted'] is! bool ||
        revision is! String || !RegExp(r'^[a-f0-9]{64}$').hasMatch(revision) || counts(row)==null ||
        (row['deleted']==true && (row['assigned']!=0 || row['completed']!=0))) {
      throw StateError('Invalid aggregate snapshot');
    }
    return row;
  }
  static Map<String,Map<String,dynamic>> local() => {for(final row in StudyMissionStorage.progressDays())
    row['date'].toString():counts(row)!};
  static Future<Map<String,dynamic>> _fetch(String owner,int epoch,Map<String,dynamic> saved,{bool full=false}) async {
    final cursor=full?null:saved['cursor'];
    final result=await AuthApi.progressDeltaR96(cursor is String?cursor:null);
    _scope(owner,epoch);
    if(result['version']!=3 || result['reset'] is! bool || result['cursor'] is! String ||
        result['days'] is! List || (result['days'] as List).length>36 ||
        result['window_start'] is! String || result['window_end'] is! String) {
      throw StateError('Invalid progress delta');
    }
    final first=result['window_start'] as String,last=result['window_end'] as String;
    if(!_date(first)||!_date(last)||first.compareTo(last)>0)throw StateError('Invalid progress window');
    final remote=result['reset']==true?<String,Map<String,dynamic>>{}:_rows(saved['remote']);
    final ack=_rows(saved['ack']);
    bool outside(String key)=>key.compareTo(first)<0||key.compareTo(last)>0;
    remote.removeWhere((key,_)=>outside(key));ack.removeWhere((key,_)=>outside(key));
    final seen=<String>{};
    for(final raw in result['days'] as List){
      final row=_map(raw),date=row['date'];
      if(date is! String||outside(date)||!seen.add(date))throw StateError('Invalid progress delta date');
      remote[date]=_record(raw,date);
    }
    return {'cursor':result['cursor'],'first':first,'last':last,'remote':remote,'ack':ack};
  }
  static Future<void> _persist(String owner,int epoch,Map<String,dynamic> next) async {
    _scope(owner,epoch);
    if(jsonEncode(ProfileStorage.progressDeltaStateR96(owner))!=jsonEncode(next)){
      await ProfileStorage.saveProgressDeltaStateR96(owner,next);
      _scope(owner,epoch);
    }
  }
  static Future<void> sync(String owner,int epoch) async {
    _scope(owner,epoch);
    final consent=ProfileStorage.progressSyncConsentR215(owner);
    if(!consent.isOdd||!AuthApi.onlineSessionVerified||resolving)return;
    void check(){
      _scope(owner,epoch);
      if(!AuthApi.onlineSessionVerified||ProfileStorage.progressSyncConsentR215(owner)!=consent)throw StateError('Progress sharing preference changed');
    }
    check();
    var saved=ProfileStorage.progressDeltaStateR96(owner);
    final now=DateTime.now(),checked=_checked;
    if(_generation!=epoch||checked==null||now.isBefore(checked)||now.difference(checked)>=const Duration(minutes:30)||saved['cursor']==null){
      saved=await _fetch(owner,epoch,saved,full:_generation!=epoch);
      check();if(resolving)return;
      await _persist(owner,epoch,saved);
      check();_generation=epoch;_checked=now;
    }
    final remote=_rows(saved['remote']),ack=_rows(saved['ack']);
    final first=saved['first'] as String,last=saved['last'] as String;
    final changes=<Map<String,dynamic>>[];
    conflict=false;
    for(final entry in local().entries){
      final date=entry.key,value=entry.value,server=remote[date],prior=ack[date];
      if(date.compareTo(first)<0||date.compareTo(last)>0)continue;
      if(server!=null&&server['deleted']==true){
        if(prior==null||prior['suppressed']!=true||prior['revision']!=server['revision']||!same(prior['local'],value))conflict=true;
        continue;
      }
      if(server!=null&&same(server,value)){
        ack[date]={'revision':server['revision'],'local':value,'suppressed':false};continue;
      }
      if(prior!=null&&prior['suppressed']==true){
        if(prior['revision']==server?['revision']&&same(prior['local'],value))continue;
        conflict=true;continue;
      }
      if((server==null&&prior==null)||(server!=null&&prior!=null&&prior['revision']==server['revision'])){
        changes.add({'date':date,'operation':'upsert','base_revision':server?['revision'],...value});
      }else{conflict=true;}
    }
    for(var i=0;i<changes.length;i+=30){
      check();if(resolving)return;
      final batch=changes.sublist(i,i+30<changes.length?i+30:changes.length);
      final sent={for(final row in batch)row['date'] as String:row};
      final result=await AuthApi.progressWriteR96(batch);
      check();
      if(result['version']!=3||result['days'] is! List||(result['days'] as List).length!=batch.length)throw StateError('Invalid progress response');
      final seen=<String>{};
      for(final raw in result['days'] as List){
        final row=_map(raw),date=row['date'];
        if(date is! String||!sent.containsKey(date)||!seen.add(date))throw StateError('Invalid progress acknowledgement');
        final current=row['current']==null?null:_record(row['current'],date);
        if(current==null){remote.remove(date);}else{remote[date]=current;}
        if(row['state']=='accepted'&&current!=null&&current['deleted']==false&&same(current,sent[date])){
          ack[date]={'revision':current['revision'],'local':counts(sent[date]),'suppressed':false};
        }else if(row['state']=='conflict'){conflict=true;}else{throw StateError('Invalid progress result');}
      }
      saved={...saved,'remote':remote,'ack':ack};
      check();await _persist(owner,epoch,saved);check();
    }
    check();
    await _persist(owner,epoch,{...saved,'remote':remote,'ack':ack});check();
  }
  /// Full snapshot for an explicit choice; does not create local study evidence.
  static Future<Map<String,dynamic>> review(String owner,int epoch) async {
    _scope(owner,epoch);
    return _fetch(owner,epoch,ProfileStorage.progressDeltaStateR96(owner),full:true);
  }
  static Future<void> resolve(String owner,int epoch,String date,Map<String,dynamic>? shownRemote,
      Map<String,dynamic>? shownLocal,String choice) async {
    _scope(owner,epoch);
    final saved=await review(owner,epoch),remote=_rows(saved['remote']),ack=_rows(saved['ack']);
    final server=remote[date],device=local()[date];
    if(server?['revision']!=shownRemote?['revision'] || (device==null)!=(shownLocal==null) ||
        (device!=null&&!same(device,shownLocal))) {
      throw StateError('Progress changed; review again');
    }
    if(choice=='keep_server'){
      if(device!=null)ack[date]={'revision':server?['revision'],'local':device,'suppressed':true};
    }else{
      if(!{'publish','delete'}.contains(choice)||choice=='publish'&&device==null)throw StateError('Invalid choice');
      final operation={'date':date,'operation':choice=='delete'?'delete':'upsert','base_revision':server?['revision'],if(choice=='publish')...device!};
      final result=await AuthApi.progressWriteR96([operation]);
      _scope(owner,epoch);
      if(result['version']!=3||result['days'] is! List||(result['days'] as List).length!=1)throw StateError('Invalid result');
      final row=_map((result['days'] as List).single);
      if(row['state']!='accepted'||row['date']!=date)throw StateError('Progress changed; review again');
      final confirmed=_record(row['current'],date);
      if(choice=='delete'?confirmed['deleted']!=true:confirmed['deleted']!=false||!same(confirmed,device))throw StateError('Invalid result');
      remote[date]=confirmed;
      if(device!=null)ack[date]={'revision':confirmed['revision'],'local':device,'suppressed':choice=='delete'};
    }
    _scope(owner,epoch);
    await _persist(owner,epoch,{...saved,'remote':remote,'ack':ack});
    _generation=epoch;_checked=DateTime.now();
  }
}
