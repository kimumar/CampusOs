import '../widgets/study_visual_m08.dart';
import '../widgets/feature_help_m01.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';

class AcademicMembership056Y extends StatefulWidget {
  const AcademicMembership056Y({super.key});
  @override State<AcademicMembership056Y> createState()=>_AcademicMembership056YState();
}
class _AcademicMembership056YState extends State<AcademicMembership056Y> {
  final search=TextEditingController(), level=TextEditingController();
  final generation=AuthApi.sessionGeneration;
  Map<String,dynamic>? data;
  int? unit;
  bool busy=false;
  String message='';
  bool get same=>generation==AuthApi.sessionGeneration;
  @override void initState(){super.initState();load();}
  @override void dispose(){search.dispose();level.dispose();super.dispose();}
  Future<void> load() async {
    if(busy||!same)return;
    setState((){busy=true;message='';});
    try{final result=await AuthApi.cwic('connect/membership/?q=${Uri.encodeQueryComponent(search.text.trim())}');if(mounted&&same)setState((){data=result;unit=null;});}
    catch(e){if(mounted&&same)setState(()=>message=AuthApi.verificationMessage(e));}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> submit() async {
    if(busy||!same||unit==null||level.text.trim().isEmpty)return;
    setState(()=>busy=true);
    try{await AuthApi.cwic('connect/membership/',method:'POST',data:{'unit_id':unit,'level':level.text.trim()});if(mounted&&same){setState(()=>busy=false);await load();}}
    catch(e){if(mounted&&same)setState(()=>message=AuthApi.verificationMessage(e));}
    finally{if(mounted)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context){
    final status=data?['status'];final units=(data?['units'] as List? ?? []).whereType<Map>().toList();
    return Scaffold(appBar:AppBar(title:const Text('Academic membership'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: "Academic membership", steps: ["Search for your university or department.", "Select a registered unit and enter your academic level.", "Request verification and refresh your status after review."])))),body:ListView(padding:const EdgeInsets.all(20),children:[
const StudyHeroM08(title:'Connect with your campus',subtitle:'Verify your academic membership to reach the right community.',icon:Icons.school_outlined,eyebrow:'ACADEMIC MEMBERSHIP'),const SizedBox(height:12),
      const Text('Your university and department must be confirmed before access to academic notices and study groups. Your subscription alone does not verify academic membership.'),const SizedBox(height:16),
      if(status=='pending'||status=='verified') ...[Text(status=='verified'?'Verified membership':'Awaiting owner review',style:Theme.of(context).textTheme.titleLarge),Text('${data?['membership']?['university']??''} / ${data?['membership']?['department']??''}'),Text('Level: ${data?['membership']?['level']??''}'),const Text('Contact support to correct your academic scope.'),TextButton(onPressed:busy?null:load,child:const Text('Refresh status'))],
      if(status=='missing') ...[TextField(controller:search,enabled:!busy,decoration:const InputDecoration(labelText:'Search university or department'),onSubmitted:(_)=>load()),TextButton(onPressed:busy?null:load,child:const Text('Search registered units')),
      if(units.isEmpty)const Text('No matching registered academic units. Contact Campus Walk support to request your institution or department.'),
      for(final u in units) ListTile(title:Text(u['name'].toString()),selected:unit==u['id'],leading:Icon(unit==u['id']?Icons.radio_button_checked:Icons.radio_button_off),onTap:busy?null:()=>setState(()=>unit=u['id'] as int)),
      TextField(controller:level,maxLength:40,enabled:!busy,onChanged:(_)=>setState((){}),decoration:const InputDecoration(labelText:'Academic level')),
      FilledButton(onPressed:busy||unit==null||level.text.trim().isEmpty?null:submit,child:const Text('Request verification'))],
      if(busy)const LinearProgressIndicator(),if(message.isNotEmpty)Text(message),if(!busy&&data==null)TextButton(onPressed:load,child:const Text('Retry')),
    ]));
  }
}
