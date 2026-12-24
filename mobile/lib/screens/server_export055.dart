import '../widgets/study_visual_m08.dart';
import 'dart:convert';
import 'dart:typed_data';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../services/manual_backup051.dart';

class ServerExport055 extends StatefulWidget {
  const ServerExport055({super.key});
  @override State<ServerExport055> createState()=>_ServerExport055State();
}
class _ServerExport055State extends State<ServerExport055> {
  final generation=AuthApi.sessionGeneration;
  final account=AuthApi.account?['id']?.toString();
  final password=TextEditingController();
  bool busy=false;
  String? message;
  bool get same=>generation==AuthApi.sessionGeneration&&account!=null&&account==AuthApi.account?['id']?.toString();
  @override void dispose(){password.dispose();super.dispose();}
  void requireAccount(){if(!mounted||!same)throw StateError('Account changed');}
  Future<void> export() async {
    if(busy||!same)return;
    final pass=password.text;
    if(pass.length<12||pass.length>256){setState(()=>message='Use a passphrase of 12–256 characters.');return;}
    setState(()=>busy=true);
    try {
      final header=await AuthApi.cwic('privacy/export/');requireAccount();
      final names=header['collections'];if(names is! List||names.length>30)throw const FormatException('Invalid export');
      final result=<String,dynamic>{'format':'server-account-export/1','account':account,'header':header,'collections':<String,dynamic>{}};
      final collections=result['collections'] as Map<String,dynamic>;
      var bytes=0;
      for(final name in names){
        if(name is! String||!RegExp(r'^[a-z_]+$').hasMatch(name))throw const FormatException('Invalid collection');
        final rows=<dynamic>[];int cursor=0;
        for(var page=0;;page++){
          if(page>=100)throw const FormatException('Assisted export required');
          requireAccount();
          final data=await AuthApi.cwic('privacy/export/?collection=$name&cursor=$cursor');requireAccount();
          final batch=data['results'];if(batch is! List)throw const FormatException('Invalid export page');
          bytes+=utf8.encode(jsonEncode(batch)).length;
          if(bytes>ManualBackup051.maxBytes~/3)throw const FormatException('Assisted export required');
          rows.addAll(batch);
          final next=data['next_cursor'];if(next==null)break;
          if(next is! int||next<=cursor)throw const FormatException('Invalid pagination');
          cursor=next;
        }
        collections[name]=rows;
      }
      requireAccount();
      final Uint8List encrypted=await ManualBackup051.seal(result,pass);requireAccount();
      final path=await FilePicker.platform.saveFile(fileName:'CampusWalk_Account_${DateTime.now().millisecondsSinceEpoch}.cwdata',type:FileType.custom,allowedExtensions:['cwdata'],bytes:encrypted);
      if(mounted&&same)setState(()=>message=path==null?'Export cancelled.':'Encrypted account data saved. This is a data-access export, not an academic restore file.');
    }catch(_){if(mounted&&same)setState(()=>message='Export did not complete. Retry or request assisted data access if your records exceed the limit. No partial export was saved.');}
    finally{if(mounted){password.clear();setState(()=>busy=false);}}
  }
  @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Server account data')),body:ListView(padding:const EdgeInsets.all(16),children:[const StudyHeroM08(title: 'Your account data', subtitle: 'Create a private, encrypted copy of supported account records.', icon: Icons.download_outlined, eyebrow: 'DATA ACCESS'),const SizedBox(height:12),
    const Text('Export selected account-owned records held on our server. This does not include every retained audit or community record, or private records stored only on this phone. Use a data-access request for other records. Keep your passphrase safe.'),
    TextField(controller:password,obscureText:true,enableSuggestions:false,autocorrect:false,enabled:!busy,decoration:const InputDecoration(labelText:'Export passphrase (12+ characters)')),
    FilledButton(onPressed:busy||!same?null:export,child:const Text('Export encrypted account data')),
    if(busy)const LinearProgressIndicator(),if(message!=null)Text(message!),
  ]));
}
