import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../widgets/feature_help_m01.dart';
import '../widgets/study_visual_m08.dart';

class UniversityLeagueR105 extends StatefulWidget {
  const UniversityLeagueR105({super.key});
  @override State<UniversityLeagueR105> createState()=>_UniversityLeagueR105State();
}
class _UniversityLeagueR105State extends State<UniversityLeagueR105> {
  final epoch=AuthApi.sessionGeneration;
  final seasons=<Map<String,dynamic>>[];
  bool busy=false;
  String? error;
  int? nextOffset;
  bool get accessible=>epoch==AuthApi.sessionGeneration&&AuthApi.canOpenCwic('connect/');
  @override void initState(){super.initState();load();}
  Future<void> load([int offset=0]) async {
    if(busy||!mounted||epoch!=AuthApi.sessionGeneration)return;
    setState((){busy=true;error=null;});
    try{
      await AuthApi.ensureOnline();if(!mounted||!accessible)return;
      final result=await AuthApi.universityLeagueR105(offset);if(!mounted||!accessible)return;
      final incoming=(result['seasons'] as List).map((e)=>Map<String,dynamic>.from(e as Map)).toList();
      setState((){if(offset==0)seasons.clear();for(final row in incoming){final index=seasons.indexWhere((e)=>e['season']==row['season']);if(index<0){seasons.add(row);}else{seasons[index]=row;}}nextOffset=result['next_offset'] as int?;});
    }catch(_){if(mounted&&accessible)setState(()=>error='Unable to load current university results. Retry online.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Widget season(Map<String,dynamic> s)=>StudyPanelM08(title:'${s['title']}',icon:Icons.emoji_events_outlined,children:[
    Text('${s['period']} · ${s['final']==true?'Final reviewed results':'Provisional published standings'}'),
    Text('${s['completed_rounds']}/${s['planned_rounds']} completed · ${s['pending_rounds']} pending · ${s['cancelled_rounds']} cancelled'),
    Text('Season ends ${s['ends_at']}'),
    for(final r in (s['table'] as List).whereType<Map>()) ...[
      ListTile(contentPadding:EdgeInsets.zero,leading:r['champion']==true?const Icon(Icons.emoji_events_outlined):Text(r['rank']==null?'—':'#${r['rank']}'),title:Text('${r['label']}'),subtitle:Text('${r['rounds_played']} rounds · ${r['round_wins']} round wins${r['champion']==true?' · Champion':''}'),trailing:Text('${((r['score_bp'] as num)/100).toStringAsFixed(2)}%')),
      LinearProgressIndicator(value:((r['score_bp'] as num)/10000).clamp(0.0,1.0).toDouble()),
    ],
  ]);
  @override Widget build(BuildContext context)=>ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(ctx,rev,child)=>Scaffold(appBar:AppBar(title:const Text('University Champions League'),actions:[IconButton(tooltip:'Refresh',onPressed:busy?null:()=>load(),icon:const Icon(Icons.refresh))]),body:!accessible?const Center(child:Text('Verified campus access required.')):StudyPageM08(children:[const StudyHeroM08(title:'Represent your university',subtitle:'Reviewed university rankings and historical champions. Free and Plus compete under the same rules.',icon:Icons.emoji_events_outlined,eyebrow:'CHAMPIONS LEAGUE'),const Align(alignment:Alignment.centerRight,child:FeatureHelpM01(feature:'University Champions League',steps:['Join eligible university competitions from Sponsored Challenges.','Each completed round contributes its normalized score equally.','Final champions appear after every scheduled round is reviewed. Cash prizes remain separate and manual.'])),if(busy)const LinearProgressIndicator(),if(error!=null)StudyNoticeM08(message:error!,error:true),if(!busy&&seasons.isEmpty)const StudyNoticeM08(message:'No reviewed season results published yet.'),for(final s in seasons)season(s),if(nextOffset!=null)OutlinedButton(onPressed:busy?null:()=>load(nextOffset!),child:const Text('More seasons'))])));
}
