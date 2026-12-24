import '../widgets/study_visual_m08.dart';
import '../widgets/feature_help_m01.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';

class NetworkSearch055n extends StatefulWidget {
  const NetworkSearch055n({super.key, this.kind});
  final String? kind;
  @override State<NetworkSearch055n> createState()=>_NetworkSearch055nState();
}
class _NetworkSearch055nState extends State<NetworkSearch055n> {
  final generation=AuthApi.sessionGeneration;
  final account=AuthApi.account?['id']?.toString();
  final input=TextEditingController();
  bool busy=false;
  String message='Search public tools and your authorized campus content. Do not enter private notes.';
  List<Map<String,dynamic>> rows=[];
  bool get allowed=>generation==AuthApi.sessionGeneration && account!=null && account==AuthApi.account?['id']?.toString() && AuthApi.onlineSessionVerified;
  bool canSee(Map<String,dynamic> row)=>(widget.kind == null || widget.kind == row['kind']) && (switch(row['kind']){'notice'=>AuthApi.canOpenCwic('connect/'),'circle'=>AuthApi.canOpenCwic('circles/'),'opportunity'=>AuthApi.canOpenCwic('opportunities/'),'tool'=>AuthApi.canOpenCwic('worklife/'),_=>false});
  @override void dispose(){input.dispose();super.dispose();}
  Future<void> search() async {
    if(!allowed||busy)return;
    final q=input.text.trim();if(q.length<2)return;
    setState((){busy=true;rows=[];message='';});
    try {
      final data=await AuthApi.cwic('search/?q=${Uri.encodeQueryComponent(q)}');
      if(!mounted||!allowed)return;
      final values=data['results'];if(values is! List)throw StateError('Invalid results');
      setState((){rows=values.whereType<Map>().map((e)=>Map<String,dynamic>.from(e)).where(canSee).toList();message=rows.where(canSee).isEmpty?'No authorized matches.':'Results are limited to 20 per category.';});
    }catch(_){if(mounted)setState(()=>message='Unable to search. Verify your connection and access.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context) => ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(context,revision,child)=>_buildContent(context));
  Widget _buildContent(BuildContext context) =>Scaffold(appBar:AppBar(title:const Text('Campus search'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: "Campus search", steps: ["Connect and verify your online access.", "Enter a search term and review the results.", "Open the relevant campus record where available."])))),body:!allowed?const Center(child:Text('Verify online access.')):ListView(padding:const EdgeInsets.all(16),children:[const StudyHeroM08(title: 'Explore your campus', subtitle: 'Search only the campus content you are authorized to view.', icon: Icons.travel_explore, eyebrow: 'CAMPUS SEARCH'),const SizedBox(height:12),TextField(controller:input,maxLength:80,onSubmitted:(_)=>search(),decoration:const InputDecoration(labelText:'Search campus content')),FilledButton(onPressed:busy?null:search,child:const Text('Search')),if(busy)const LinearProgressIndicator(),Text(message),for(final r in rows.where(canSee))ListTile(title:Text('${r['title']??''}'),subtitle:Text('${r['kind']??''}'))]));
}
