import 'university_league_r105.dart';
import 'championship_attempt_r101.dart';
import 'coding_attempt_r149.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:pdf/pdf.dart';
import 'package:printing/printing.dart';
import 'dart:convert';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../services/auth_api.dart';
import '../services/trust052.dart';
import '../widgets/feature_help_m01.dart';
import '../widgets/study_visual_m08.dart';
import '../widgets/sponsor_placement_r70.dart';

class SponsoredChallengesR70 extends StatefulWidget {
  const SponsoredChallengesR70({super.key});
  @override State<SponsoredChallengesR70> createState()=>_SponsoredChallengesR70State();
}
class _SponsoredChallengesR70State extends State<SponsoredChallengesR70>{
  final epoch=AuthApi.sessionGeneration;
  bool busy=false,enabled=false;
  String? error;
  int? nextOffset;
  List<Map<String,dynamic>> challenges=[];
  final selectedTeams=<String,String>{};
  bool get accessible=>epoch==AuthApi.sessionGeneration && AuthApi.canOpenCwic('connect/');
  @override void initState(){super.initState();run();}
  Future<void> run([Map<String,dynamic>? action,int offset=0]) async {
    if(!mounted || busy || epoch!=AuthApi.sessionGeneration)return;
    setState((){busy=true;error=null;});
    try{
      await AuthApi.ensureOnline();if(!mounted || !accessible)return;
      final result=await AuthApi.sponsoredChallengesR70(action,offset);
      if(mounted && accessible)setState((){enabled=result['enabled']==true;nextOffset=result['next_offset'] as int?;final loaded=(result['challenges'] as List).map((r)=>Map<String,dynamic>.from(r as Map)).toList();challenges=offset==0?loaded:[...challenges,...loaded.where((r)=>!challenges.any((existing)=>existing['id']==r['id']))];});
    }catch(e){if(mounted && epoch==AuthApi.sessionGeneration)setState(()=>error=AuthApi.verificationMessage(e));}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> timedAssessment(Map<String,dynamic> c) async {
    if(busy||!accessible)return;
    final proceed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Open timed assessment'),content:const Text('One attempt only. The server timer continues even if you close the app. Answers are not saved on your device if you exit. Use no external assistance.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Continue'))]));
    if(proceed!=true||!mounted||!accessible||busy)return;
    setState((){busy=true;error=null;});
    try{await AuthApi.ensureOnline();if(!mounted||!accessible)return;final result=await AuthApi.sponsoredChallengesR70({'action':'timed_start','id':c['id']});if(!mounted||!accessible)return;final assessment=Map<String,dynamic>.from(result['assessment'] as Map);await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>ChampionshipAttemptR101(campaign:c['id'].toString(),assessment:assessment)));}
    catch(e){if(mounted&&accessible)setState(()=>error=AuthApi.verificationMessage(e));}
    finally{if(mounted)setState(()=>busy=false);}
    if(mounted&&accessible)await run();
  }
  Future<void> codingAssessment(Map<String,dynamic> c) async {
    if(busy||!accessible)return;
    final proceed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Open coding assessment'),content:const Text('One timed attempt. Source is submitted for independent human review and is never executed by Campus Walk. Leaving can clear unsent work.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Continue'))]));
    if(proceed!=true||!mounted||!accessible||busy)return;
    setState((){busy=true;error=null;});
    try{await AuthApi.ensureOnline();if(!mounted||!accessible)return;final result=await AuthApi.sponsoredChallengesR70({'action':'coding_start','id':c['id']});if(!mounted||!accessible)return;await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>CodingAttemptR149(campaign:c['id'].toString(),assessment:Map<String,dynamic>.from(result['coding_assessment'] as Map))));}
    catch(e){if(mounted&&accessible)setState(()=>error=AuthApi.verificationMessage(e));}
    finally{if(mounted)setState(()=>busy=false);}
    if(mounted&&accessible)await run();
  }
  Future<void> recovery(Map<String,dynamic> c) async {
    if(busy||!accessible)return;
    setState(()=>busy=true);
    try{await AuthApi.ensureOnline();if(!mounted||!accessible)return;await AuthApi.sponsoredChallengesR70({'action':'integrity_recovery_request','id':c['id']});if(mounted&&accessible)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Recovery requested. Meet the organizer for supervised approval; the original deadline continues.')));}
    catch(e){if(mounted&&accessible)setState(()=>error=AuthApi.verificationMessage(e));}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> timedAppeal(Map<String,dynamic> c) async {
    final controller=TextEditingController();
    final reason=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Request assessment review'),content:TextField(controller:controller,maxLength:400,maxLines:4,decoration:const InputDecoration(labelText:'Explain the issue without private details')),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,controller.text.trim()),child:const Text('Submit review request'))]));
    controller.dispose();if(reason!=null&&reason.isNotEmpty&&mounted&&accessible)await run({'action':c['coding'] is Map?'coding_appeal':'timed_appeal','id':c['id'],'reason':reason});
  }
  Future<void> finalistAck(Map<String,dynamic> c,Map status) async {
    if(busy||!accessible)return;
    final password=TextEditingController();
    String? factor;
    try {
      final choice=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Confirm supervised verification'),content:Column(mainAxisSize:MainAxisSize.min,children:[const Text('Only confirm while meeting your assigned supervisor. Authenticate privately; never disclose your password to the reviewer.'),TextField(controller:password,obscureText:true,decoration:const InputDecoration(labelText:'Current password'))]),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),if(CampusTrust.googleAvailable)TextButton(onPressed:()=>Navigator.pop(ctx,'google'),child:const Text('Verify Google')),if(CampusTrust.appleAvailable)TextButton(onPressed:()=>Navigator.pop(ctx,'apple'),child:const Text('Verify Apple')),FilledButton(onPressed:()=>Navigator.pop(ctx,'password'),child:const Text('Confirm'))]));
      if(choice==null||!mounted||!accessible||busy)return;
      factor=choice=='password'?null:choice;
      setState(()=>busy=true);
      try {await AuthApi.acknowledgeFinalistR153(c['id'].toString(),status['id'].toString(),factor==null?password.text:'',reauthProvider:factor);}
      catch(e){if(mounted&&accessible)setState(()=>error=AuthApi.verificationMessage(e));return;}
      finally{if(mounted)setState(()=>busy=false);}
      if(mounted&&accessible)await run();
    }finally{password.clear();password.dispose();}
  }
  Future<void> finalistAppeal(Map<String,dynamic> c,Map status) async {
    final reason=TextEditingController();
    try{final value=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Independent finalist appeal'),content:TextField(controller:reason,maxLength:400,maxLines:4,decoration:const InputDecoration(labelText:'Explain why the verification should be reviewed')),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,reason.text.trim()),child:const Text('Submit appeal'))]));if(value!=null&&value.isNotEmpty&&mounted&&accessible)await run({'action':'finalist_appeal','id':c['id'],'case':status['id'],'reason':value});}finally{reason.dispose();}
  }
  Future<void> evidence(Map<String,dynamic> c) async {
    final description=TextEditingController();
    final form=GlobalKey<FormState>();String encoded='',filename='';String? fileError;
    final result=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(dialogContext,update)=>AlertDialog(title:const Text('Submit challenge evidence'),content:Form(key:form,child:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[const Text('Describe your work and optionally attach a PDF, PNG or JPEG up to 128 KiB. An independent reviewer must verify it. Do not include private or financial details.'),TextFormField(controller:description,maxLength:1000,maxLines:3,decoration:const InputDecoration(labelText:'Explain your evidence'),validator:(v)=>(v??'').trim().isEmpty?'Required':null),OutlinedButton.icon(icon:const Icon(Icons.attach_file),label:const Text('Attach proof'),onPressed:() async {try{final picked=await FilePicker.platform.pickFiles(type:FileType.custom,allowedExtensions:['pdf','png','jpg','jpeg'],withData:false,withReadStream:true,allowMultiple:false);if(picked==null || !dialogContext.mounted)return;final file=picked.files.single;if(file.size<=0 || file.size>128*1024 || file.readStream==null){update(()=>fileError='Choose a nonempty file no larger than 128 KiB.');return;}final bytes=<int>[];await for(final part in file.readStream!){bytes.addAll(part);if(bytes.length>128*1024)throw StateError('File exceeds proof limit');}if(!dialogContext.mounted)return;update((){encoded=base64Encode(bytes);filename=file.name;fileError=null;});}catch(_){if(dialogContext.mounted)update(()=>fileError='Unable to read the attachment.');}}),if(filename.isNotEmpty)Text(filename),if(fileError!=null)Text(fileError!),if(encoded.isNotEmpty)TextButton(onPressed:()=>update((){encoded='';filename='';fileError=null;}),child:const Text('Remove attachment'))]))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:(){if(form.currentState!.validate())Navigator.pop(ctx,{'action':'submit','id':c['id'],'description':description.text,'encoded':encoded});},child:const Text('Submit'))])));
    description.dispose();if(result!=null && mounted && accessible)await run(result);
  }

  Future<void> exportCertificate(Map cert,String group) async {
    if(!accessible)return;
    try {
      final pdf=pw.Document();
      // Core-font fallback avoids network font requests; original Unicode text remains in the in-app certificate.
      String safe(Object? v)=>v.toString().replaceAll(RegExp(r'[^\x20-\x7E]'),'?');
      pdf.addPage(pw.Page(pageFormat:PdfPageFormat.a4.landscape,build:(_)=>pw.Container(padding:const pw.EdgeInsets.all(36),decoration:pw.BoxDecoration(border:pw.Border.all(color:PdfColors.deepPurple,width:3)),child:pw.Column(mainAxisAlignment:pw.MainAxisAlignment.center,crossAxisAlignment:pw.CrossAxisAlignment.center,children:[pw.Text('CAMPUS WALK',style:pw.TextStyle(fontSize:22,color:PdfColors.deepPurple)),pw.SizedBox(height:24),pw.Text('Certificate of Achievement',style:pw.TextStyle(fontSize:32,fontWeight:pw.FontWeight.bold)),pw.SizedBox(height:16),pw.Text(safe(cert['title']),style:const pw.TextStyle(fontSize:20)),pw.Text(safe(group)),pw.Text('Verified rank: ${cert['rank']}'),pw.SizedBox(height:24),pw.Text('Certificate code: ${cert['code']}'),pw.Text('Issued: ${safe(cert['issued_at'])}'),pw.SizedBox(height:10),pw.Text('Campus Walk owner verification is available using the certificate code. Validity is subject to current result review.')]))));
      final bytes=await pdf.save();if(mounted && accessible)await Printing.sharePdf(bytes:bytes,filename:'CampusWalk-Challenge-Certificate.pdf');
    }catch(e){if(mounted && accessible)setState(()=>error='Certificate export unavailable. You can copy the certificate details.');}
  }
  Widget challenge(Map<String,dynamic> c){
    final id=c['id'].toString();final teams=(c['teams'] as List).whereType<Map>().toList();final cert=c['certificate'];final timed=c['timed'];final verification=c['finalist_verification'];
    return StudyPanelM08(title:c['title'].toString(),icon:Icons.emoji_events_outlined,children:[
      Text('${c['kind']}'.replaceAll('_',' ')),Text('${c['description']}'),Text('Scoring: ${c['mode']} · ${c['criteria']}'),Text('Starts: ${c['starts_at']}\nEnds: ${c['ends_at']}'),
      if(c['cash_kobo']!=0)Text('Cash per eligible winner: ₦${((c['cash_kobo'] as num)/100).toStringAsFixed(2)}'),
      if(c['position_pools_kobo'] is List)...[for(final e in (c['position_pools_kobo'] as List).asMap().entries)Text('Position ${e.key+1} pool: ₦${((e.value as num)/100).toStringAsFixed(2)}'),Text('${c['prize_terms']}')],
      if((c['my_cash_award_kobo'] as num? ?? 0)>0)Text('Your approved result allocation: ₦${((c['my_cash_award_kobo'] as num)/100).toStringAsFixed(2)} · manual payment and reconciliation required.'),if('${c['noncash']}'.isNotEmpty)Text('Noncash prize: ${c['noncash']}'),
      if(c['can_join']==true && c['mode']=='team')DropdownButtonFormField<String>(decoration:const InputDecoration(labelText:'Choose team'),initialValue:teams.any((t)=>t['id']==selectedTeams[id])?selectedTeams[id]:null,items:[for(final t in teams)DropdownMenuItem(value:t['id'].toString(),child:Text('${t['label']}'))],onChanged:busy?null:(v)=>setState(()=>selectedTeams[id]=v??'')),
      if(c['integrity'] is Map && c['integrity']['protected']==true)...[
        const StudyNoticeM08(message:'Protected competition · No outside assistance. Independent verification required before official results.'),
        if(c['integrity']['rules'] is Map)for(final value in (c['integrity']['rules'] as Map).entries.where((e)=>e.key!='championship'&&e.key!='qualification_for'))Text('${value.value}'),
      ],
      if(verification is Map)...[
        Text('Finalist verification: ${verification['state']}'),
        if('${verification['reason']}'.isNotEmpty)Text('${verification['reason']}'),
        if('${verification['appeal_reason']}'.isNotEmpty)Text('${verification['appeal_reason']}'),
        if(verification['can_acknowledge']==true)OutlinedButton(onPressed:busy?null:()=>finalistAck(c,verification),child:const Text('Confirm supervised verification')),
        if(verification['can_appeal']==true)OutlinedButton(onPressed:busy?null:()=>finalistAppeal(c,verification),child:const Text('Request independent finalist appeal')),
      ],
      if(c['can_join']==true)FilledButton(onPressed:busy || (c['mode']=='team' && (selectedTeams[id]??'').isEmpty)?null:() async {
        final i=c['integrity'];
        if(i is Map && i['protected']==true){final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Acknowledge protected competition rules'),content:const Text('I have read the displayed rules and agree to independent verification before official results.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Acknowledge and join'))]));if(confirmed!=true||!mounted||!accessible)return;}
        await run({'action':'join','id':id,'team':selectedTeams[id]??'','integrity_ack':i is Map?i['digest']??'':''});
      },child:const Text('Join challenge')),
      if(c['joined']==true)Text('Enrolled · ${c['my_group']??''}'),if(c['disqualification']!=null)Text('Disqualified: ${c['disqualification']}'),for(final entry in (c['my_submissions'] as List? ?? []).whereType<Map>())ListTile(contentPadding:EdgeInsets.zero,title:Text('${entry['day']} · ${entry['points']==null?'Pending review':'${entry['points']} points'}'),subtitle:Text('${entry['description']}\n${entry['reason']}')),if(c['can_submit']==true)OutlinedButton(onPressed:busy?null:()=>evidence(c),child:const Text('Submit evidence')),
      if(c['coding'] is Map)...[
        const StudyNoticeM08(message:'Coding assessment · independent human judging, no server execution.'),
        if(c['coding']['submitted']==true)Text(c['coding']['provisional_points']==null?'Source recorded; awaiting review.':'Reviewed score: ${c['coding']['provisional_points']}'),
        for(final f in (c['coding']['feedback'] as List? ?? []))Text('${f['reason']} · Rubric: ${f['values']}'),
        if(c['coding']['can_start']==true&&c['coding']['attempted']==true&&c['integrity'] is Map&&c['integrity']['protected']==true)OutlinedButton(onPressed:busy?null:()=>recovery(c),child:const Text('Request supervised recovery')),
        if(c['coding']['can_start']==true)FilledButton(onPressed:busy?null:()=>codingAssessment(c),child:Text(c['coding']['attempted']==true?'Resume coding assessment':'Start coding assessment')),
        if(c['coding']['can_appeal']==true)OutlinedButton(onPressed:busy?null:()=>timedAppeal(c),child:const Text('Request coding review')),
        if(c['coding']['appeal_until']!=null)Text('Appeal deadline: ${c['coding']['appeal_until']}'),
      ],
      if(timed is Map)...[
        StudyNoticeM08(message:'Timed assessment · ${timed["question_count"]} questions · ${timed["duration_seconds"]} seconds. One attempt, equal scoring conditions.'),
        if(timed['qualification_required']==true)Text(timed['qualified']==true?'Selected representative from the reviewed qualification round.':'Not selected for this championship final.'),
        if(timed['expired_with_committed_answers']==true)Text(timed['points']==null?'Time ended. Committed answers retained; scores appear after the competition.':'Time ended. Committed assessment score: ${timed["points"]} points.'),
        if(timed['submitted']==true)Text(timed['points']==null?'Submission recorded. Scores appear after the competition ends.':'Recorded assessment score: ${timed["points"]} points.'),
        if(timed['can_start']==true&&timed['attempted']==true&&c['integrity'] is Map&&c['integrity']['protected']==true)OutlinedButton(onPressed:busy?null:()=>recovery(c),child:const Text('Request supervised recovery')),
        if(timed['can_start']==true)FilledButton.icon(onPressed:busy?null:()=>timedAssessment(c),icon:const Icon(Icons.timer_outlined),label:Text(timed['attempted']==true?'Resume assessment':'Start assessment')),
        if(timed['can_appeal']==true)OutlinedButton.icon(onPressed:busy?null:()=>timedAppeal(c),icon:const Icon(Icons.rate_review_outlined),label:const Text('Request assessment review')),
        if(timed['appeal_reviewed']==true)const Text('Your review request has been adjudicated.'),
        Text('Appeal deadline: ${timed["appeal_until"]}'),
      ],
      if(c['integrity_hold']==true)const StudyNoticeM08(message:'Historical result held for independent review or financial reconciliation. Awards are not authorized.'),
      if(c['cancelled']==true)Text('Cancelled: ${c['cancellation_reason']}'),Text(c['final']==true?'Final leaderboard':'Provisional leaderboard',style:Theme.of(context).textTheme.titleMedium),
      for(final row in (c['leaderboard'] as List).whereType<Map>())ListTile(contentPadding:EdgeInsets.zero,leading:Text('#${row['rank']}'),title:Text('${row['label']}'),subtitle:Text('${row['members']} enrolled · ${row['numerator']}/${row['denominator']} points per member')),
      if(cert is Map)...[const Divider(),Text('Verified achievement · Rank ${cert['rank']}'),if(cert['trophy']==true)const ListTile(leading:Icon(Icons.emoji_events_outlined),title:Text('Campus Walk winner trophy')),SelectableText('${cert['code']}'),Text('Issued ${cert['issued_at']}'),OutlinedButton.icon(icon:const Icon(Icons.copy),onPressed:()=>Clipboard.setData(ClipboardData(text:'Campus Walk achievement\n${cert['title']}\nRank ${cert['rank']}\n${cert['code']}\nIssued ${cert['issued_at']}')),label:const Text('Copy certificate details')),OutlinedButton.icon(icon:const Icon(Icons.picture_as_pdf_outlined),onPressed:()=>exportCertificate(cert,'${c['my_group']??''}'),label:const Text('Export certificate PDF'))],
    ]);
  }
  @override Widget build(BuildContext context)=>ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(ctx,rev,child)=>Scaffold(appBar:AppBar(title:const Text('Sponsored Challenges'),actions:[IconButton(onPressed:busy?null:()=>run(),icon:const Icon(Icons.refresh))]),body:!accessible?const Center(child:Text('Verified campus access required.')):StudyPageM08(children:[const StudyHeroM08(title:'Compete. Learn. Achieve.',subtitle:'Campus competitions with reviewed evidence and transparent scores. Equal access for Free and Plus.',icon:Icons.emoji_events_outlined,eyebrow:'CAMPUS CHALLENGES'),const Align(alignment:Alignment.centerRight,child:FeatureHelpM01(feature:'Sponsored Challenges',steps:['Choose an eligible challenge and read its scoring and prize terms.','Join before the start; complete the timed assessment or submit the required evidence.','Review the leaderboard and final achievement details.'])),OutlinedButton.icon(onPressed:busy?null:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const UniversityLeagueR105())),icon:const Icon(Icons.emoji_events_outlined),label:const Text('University Champions League')),const SponsorPlacementR70(placement:'challenges'),if(busy)const LinearProgressIndicator(),if(error!=null)StudyNoticeM08(message:error!,error:true),if(!busy && challenges.isEmpty)StudyNoticeM08(message:enabled?'No eligible competitions available.':'Sponsored competitions are not yet available.',icon:Icons.emoji_events_outlined),for(final c in challenges)challenge(c),if(nextOffset!=null)OutlinedButton(onPressed:busy?null:()=>run(null,nextOffset!),child:const Text('More competitions'))])));
}

class CampusPromotedEventsR70 extends StatelessWidget{
  const CampusPromotedEventsR70({super.key});
  @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Campus Events')),body:const StudyPageM08(children:[StudyHeroM08(title:'Campus events',subtitle:'Discover reviewed event promotions when available.',icon:Icons.event_outlined,eyebrow:'CAMPUS EVENTS'),Align(alignment:Alignment.centerRight,child:FeatureHelpM01(feature:'Campus Events',steps:['Open this page to see available reviewed event promotions.','Expand the labelled card to read event information.','Confirm event details with the organizer.'])),VoluntaryListingsM27B(placement:'events')]));
}
