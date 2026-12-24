import '../widgets/study_visual_m08.dart';
import 'package:flutter/material.dart';
import '../core/biometric_presentation056.dart';
import '../services/auth_api.dart';
import '../services/trust052.dart';
class TrustSettings052 extends StatefulWidget {
  const TrustSettings052({super.key});
  @override State<TrustSettings052> createState()=>_TrustSettings052State();
}
class _TrustSettings052State extends State<TrustSettings052> {
  List<dynamic> devices=[];List<dynamic> identities=[];bool biometric=false,busy=false,hasPassword=true;String status='';String? currentKeyId;
  BiometricKind056 biometricKind = BiometricKind056.generic;
  bool biometricAvailable = false;
  @override void initState(){super.initState();load();}
  Future<void> load() async {
    try{final b=await CampusTrust.biometricEnabled();final available=await CampusTrust.biometricAvailable();final kind=await CampusTrust.biometricKind();if(mounted)setState((){biometric=b;biometricAvailable=available;biometricKind=kind;});if(!CampusTrust.enabled)return;final d=await AuthApi.registeredDevices();final i=await AuthApi.linkedProviders();if(mounted)setState((){devices=d['results'] as List;currentKeyId=d['current_key_id'] as String?;identities=i['results'] as List;hasPassword=i['has_password']!=false;});}
    catch(_){if(mounted)setState(()=>status='Unable to load registered devices.');}
  }
  Future<void> action(Future<void> Function() fn) async {
    if(busy)return;setState(()=>busy=true);
    try{await fn();if(mounted)setState(()=>status='Updated.');await load();}
    catch(_){if(mounted)setState(()=>status='Unable to complete the change. Check enrolled biometrics, your connection, or sign in again.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> confirm(String? provider,String? id,{bool unlink=false}) async {
    if(!hasPassword){
      final available=identities.whereType<String>().where((p)=>(p=='google'&&CampusTrust.googleAvailable || p=='apple'&&CampusTrust.appleAvailable) && (!unlink || p!=provider)).toList();
      if(available.isEmpty){setState(()=>status='Keep a usable linked sign-in method, or set a password through verified email recovery.');return;}
      final factor=await showDialog<String>(context:context,builder:(ctx)=>SimpleDialog(title:const Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[Text('Verify linked account'),SizedBox.shrink()]),children:[for(final p in available)SimpleDialogOption(onPressed:()=>Navigator.pop(ctx,p),child:Text('Verify $p'))]));
      if(factor!=null&&mounted)await action(()=>provider==null?AuthApi.revokeDevice(id!,'',reauthProvider:factor):(unlink?AuthApi.unlinkProvider(provider,'',reauthProvider:factor):AuthApi.linkProvider(provider,'',reauthProvider:factor)));
      return;
    }
    final c=TextEditingController();
    try{final result=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(title:Text(provider==null?'Revoke device':unlink?'Unlink $provider':'Link $provider'),content:Column(mainAxisSize:MainAxisSize.min,children:[const SizedBox.shrink(),TextField(controller:c,obscureText:true,decoration:const InputDecoration(labelText:'Current password'))]),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,c.text),child:const Text('Confirm'))]));
      if(result!=null&&mounted)await action(()=>provider==null?AuthApi.revokeDevice(id!,result):(unlink?AuthApi.unlinkProvider(provider,result):AuthApi.linkProvider(provider,result)));
    }finally{c.dispose();}
  }
  @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Account security')),body:ListView(children:[const StudyHeroM08(title: 'Protect your Campus Walk account', subtitle: 'Manage trusted devices and supported sign-in methods.', icon: Icons.verified_user_outlined, eyebrow: 'ACCOUNT SECURITY'),const SizedBox(height:12),
    if(CampusTrust.enabled) const Padding(padding:EdgeInsets.all(16),child:Text('You may register two devices. Signing in on another device revokes the previous online session. Offline authorization remains time limited.')),
    if(CampusTrust.localBiometrics && AuthApi.biometricRecoveryNeeded) const Padding(padding:EdgeInsets.all(16),child:Text('Biometric protection needs to be set up again. Your current session is signed in, but will not be remembered until protection is restored.')),
    if(CampusTrust.localBiometrics) SwitchListTile(secondary:Icon(biometricKind.icon),title:Text('${biometricKind.label} unlock'),subtitle:Text(biometricAvailable?'Protect your saved session with your phone biometrics. Password sign-in remains available.':'Supported biometrics are unavailable. Check your phone settings or sign in with your password or linked account.'),value:biometric,onChanged:busy || (!biometric && !biometricAvailable)?null:(v)=>action(()=>AuthApi.setBiometric(v))),
    if(CampusTrust.localBiometrics && !biometricAvailable) TextButton(onPressed:busy?null:load,child:const Text('Check biometric availability again')),
    if(CampusTrust.googleAvailable)ListTile(title:const Text('Link Google account'),onTap:busy?null:()=>confirm('google',null)),
    if(CampusTrust.appleAvailable)ListTile(title:const Text('Link Apple account'),onTap:busy?null:()=>confirm('apple',null)),
    for(final provider in identities.whereType<String>())ListTile(title:Text('Linked $provider account'),trailing:TextButton(onPressed:busy?null:()=>confirm(provider,null,unlink:true),child:const Text('Unlink'))),
    for(final d in devices.whereType<Map>())ListTile(title:Text((d['label']??'').toString().isEmpty?'Registered device':d['label'].toString()),subtitle:Text('${d["key_id"]==currentKeyId?"This device · ":""}${d["created_at"]}'),trailing:TextButton(onPressed:busy?null:()=>confirm(null,d['key_id'].toString()),child:Text(d['key_id']==currentKeyId?'Sign out & revoke':'Revoke'))),
    if(busy)const LinearProgressIndicator(),if(status.isNotEmpty)Padding(padding:const EdgeInsets.all(12),child:Text(status)),
  ]));
}
