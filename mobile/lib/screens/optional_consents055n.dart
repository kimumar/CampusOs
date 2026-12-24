import '../widgets/study_visual_m08.dart';
import '../widgets/feature_help_m01.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';
class OptionalConsents055n extends StatefulWidget {
  const OptionalConsents055n({super.key});
  @override State<OptionalConsents055n> createState()=>_OptionalConsents055nState();
}
class _OptionalConsents055nState extends State<OptionalConsents055n> {
  final session=AuthApi.sessionGeneration;
  final account=AuthApi.account?['id']?.toString();
  bool busy=false;
  String message='Optional consent is separate from access and terms.';
  List<Map<String,dynamic>> rows=[];
  bool get allowed=>session==AuthApi.sessionGeneration&&account!=null&&account==AuthApi.account?['id']?.toString()&&AuthApi.onlineSessionVerified;
  @override void initState(){super.initState();load();}
  Future<void> load() async {
    if(!allowed||busy)return;
    setState(()=>busy=true);
    try{final data=await AuthApi.cwic('privacy/consents/');if(!mounted||!allowed)return;final raw=data['results'];if(raw is! List)throw StateError('Invalid response');setState(()=>rows=raw.whereType<Map>().map((r)=>Map<String,dynamic>.from(r)).toList());}
    catch(_){if(mounted)setState((){rows=[];message='Unable to load consent choices.';});}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> change(int id,bool value) async {
    if(!allowed||busy)return;
    setState(()=>busy=true);
    try{await AuthApi.cwic('privacy/consents/',method:'POST',data:{'id':id,'granted':value});if(mounted&&allowed)setState(()=>message='Choice recorded.');}
    catch(_){if(mounted)setState(()=>message='Unable to record choice. Refresh and try again.');}
    finally{if(mounted)setState(()=>busy=false);}
    if(mounted&&allowed)await load();
  }
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('Optional consent'),
      actions: [
        IconButton(onPressed: busy ? null : load, icon: const Icon(Icons.refresh)),
      ],
      bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: 'Optional consent', steps: ['Verify your account to review choices.', 'Grant or withdraw optional consent as desired.', 'Refresh to confirm your recorded choice.']))),
    ),
    body: !allowed ? const Center(child: Text('Verify your account.')) : ListView(
      padding: const EdgeInsets.all(16),
      children: [
const StudyHeroM08(title:'Your choices matter',subtitle:'Manage optional permissions without affecting essential account rights.',icon:Icons.verified_user_outlined,eyebrow:'PRIVACY CHOICES'),const SizedBox(height:12),
        Text(message),
        if (busy) const LinearProgressIndicator(),
        for (final row in rows)
          Card(child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('${row['title']} — version ${row['version']}'),
                Text('${row['body']}'),
                Text(row['granted'] == true ? 'Granted' : 'Not granted'),
                Wrap(children: [
                  TextButton(
                    onPressed: busy || row['id'] is! int ? null : () => change(row['id'] as int, true),
                    child: const Text('Grant consent'),
                  ),
                  TextButton(
                    onPressed: busy || row['id'] is! int ? null : () => change(row['id'] as int, false),
                    child: const Text('Withdraw / decline'),
                  ),
                ]),
              ],
            ),
          )),
      ],
    ),
  );
}
