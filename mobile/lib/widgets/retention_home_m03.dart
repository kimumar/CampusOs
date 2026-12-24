import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../screens/server_growth_m03_screen.dart';

/// Consent-controlled in-app delivery only. No push, email or tracking.
class RetentionHomeM03 extends StatefulWidget {
  const RetentionHomeM03({super.key,this.active=true});
  final bool active;
  @override State<RetentionHomeM03> createState()=>_RetentionHomeM03State();
}
class _RetentionHomeM03State extends State<RetentionHomeM03> with WidgetsBindingObserver {
  final epoch=AuthApi.sessionGeneration;
  String? prompt;
  int generation=0;
  static const messages={'first_focus':'Start a manageable 25-minute study block.','return_focus':'Resume your study routine with one short focus block.','continue_focus':'Keep your routine: plan your next study block.'};
  bool get eligible=>mounted&&widget.active&&epoch==AuthApi.sessionGeneration&&AuthApi.onlineSessionVerified&&AuthApi.hasUsableAccess&&AuthApi.remoteFeatureEnabled('challenges');
  @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);_load();}
  @override void didUpdateWidget(covariant RetentionHomeM03 oldWidget){super.didUpdateWidget(oldWidget);if(widget.active&&!oldWidget.active) {
    _load();
  } else if(!widget.active&&oldWidget.active){generation++;prompt=null;}}
  @override void dispose(){WidgetsBinding.instance.removeObserver(this);generation++;super.dispose();}
  @override void didChangeAppLifecycleState(AppLifecycleState state){if(state==AppLifecycleState.resumed){_load();}else if(mounted){generation++;setState(()=>prompt=null);}}
  Future<void> _load() async {
    final n=++generation;if(mounted)setState(()=>prompt=null);
    if(!eligible)return;
    try{final data=await AuthApi.serverGrowthM03(null);if(eligible&&n==generation&&data['opted_in']==true&&messages.containsKey(data['prompt']))setState(()=>prompt=messages[data['prompt']]);}catch(_){/* No stale or offline marketing suggestions. */}
  }
  @override Widget build(BuildContext context)=>ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(context,revision,child)=>_buildContent(context));
  Widget _buildContent(BuildContext context){
    if(!eligible||prompt==null)return const SizedBox.shrink();
    return Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
      Text('Your next study step',style:Theme.of(context).textTheme.titleMedium),
      Text(prompt!),Wrap(spacing:8,children:[TextButton(onPressed:()=>setState(()=>prompt=null),child:const Text('Dismiss')),OutlinedButton(onPressed:()async{setState(()=>prompt=null);await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const ServerGrowthM03Screen()));if(mounted)await _load();},child:const Text('Online study goals'))]),
    ])));
  }
}
