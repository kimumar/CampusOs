import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../screens/campus_network050.dart';

/// Rebuilds covered routes when the verified account policy changes, including
/// routes opened from another feature. No destructive edits or replay of actions.
class RemoteFeatureGateR36 extends StatelessWidget {
  const RemoteFeatureGateR36({super.key, required this.feature, required this.builder});
  final String feature;
  final WidgetBuilder builder;
  @override Widget build(BuildContext context) => AuthApi.protectedStudyFeatures.contains(feature)
      ? _ProtectedStudyGateR155(feature:feature, builder:_policyBody)
      : _policyBody(context);
  Widget _policyBody(BuildContext context) => ValueListenableBuilder<int>(
    valueListenable:AuthApi.remotePolicyChanges,
    builder:(context, revision, child) {
      if(!AuthApi.remoteFeatureEnabled(feature)) {
        return Scaffold(
        appBar:AppBar(title:const Text('Feature unavailable')),
        body:Center(child:Padding(padding:const EdgeInsets.all(24),child:Column(mainAxisSize:MainAxisSize.min,children:[
          Text(AuthApi.legalReviewRequired?'Review the latest published policies before continuing. Your saved records are unchanged.':'This feature is currently unavailable under the remote configuration. Your saved records are unchanged.'),
          if(AuthApi.onlineSessionVerified)TextButton(onPressed:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const CampusFeedScreen(path:'policies/',title:'Published policies'))),child:const Text('Review published policies')),
        ]))));
      }
      final notices=AuthApi.account?['remote_contextual_notices'];
      final notice=notices is Map?notices[feature]:null;
      return Column(children:[
        if(notice is String && notice.isNotEmpty)Material(child:SafeArea(bottom:false,child:ExpansionTile(title:const Text('Current feature guidance'),children:[Padding(padding:const EdgeInsets.all(12),child:Text(notice))]))),
        Expanded(child:builder(context)),
      ]);
    });
}


class _ProtectedStudyGateR155 extends StatefulWidget {
  const _ProtectedStudyGateR155({required this.feature,required this.builder});
  final String feature;
  final WidgetBuilder builder;
  @override State<_ProtectedStudyGateR155> createState()=>_ProtectedStudyGateR155State();
}
class _ProtectedStudyGateR155State extends State<_ProtectedStudyGateR155> with WidgetsBindingObserver {
  bool _ready=false,_checking=false,_current=false;
  int _epoch=-1;
  @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);AuthApi.remotePolicyChanges.addListener(_policy);}
  @override void dispose(){WidgetsBinding.instance.removeObserver(this);AuthApi.remotePolicyChanges.removeListener(_policy);super.dispose();}
  void _policy(){if(mounted)setState((){if(AuthApi.protectedStudyBlocked||_epoch!=AuthApi.sessionGeneration)_ready=false;});}
  @override void didChangeDependencies(){super.didChangeDependencies();final current=ModalRoute.of(context)?.isCurrent??true;if(current&&!_current){_ready=false;WidgetsBinding.instance.addPostFrameCallback((_){if(mounted&&_current)_verify();});}_current=current;}
  @override void didChangeAppLifecycleState(AppLifecycleState state){if(state==AppLifecycleState.resumed&&_current&&mounted){setState(()=>_ready=false);_verify();}}
  Future<void> _verify()async{
    if(_checking||!mounted)return;
    final epoch=AuthApi.sessionGeneration;
    setState((){_checking=true;_ready=false;});
    var allowed=false;
    try{await AuthApi.requireProtectedStudyAccess();allowed=true;}catch(_){/* Fail closed on a connected verification failure. */}
    if(mounted)setState((){_epoch=epoch;_checking=false;_ready=allowed&&epoch==AuthApi.sessionGeneration&&!AuthApi.protectedStudyBlocked;});
  }
  @override Widget build(BuildContext context){
    if(_ready&&_epoch==AuthApi.sessionGeneration&&!AuthApi.protectedStudyBlocked)return widget.builder(context);
    return Scaffold(appBar:AppBar(title:const Text('Study access')),body:Center(child:_checking?const CircularProgressIndicator():Column(mainAxisSize:MainAxisSize.min,children:[const Padding(padding:EdgeInsets.all(24),child:Text('Study assistance is held during a protected competition, or current access could not be verified. Your saved work is unchanged.')),TextButton(onPressed:_verify,child:const Text('Recheck access'))])));
  }
}
