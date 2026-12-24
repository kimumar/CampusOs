import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

/// User-initiated navigation only: no selected file, filename, token or account data.
class DocumentImportHelpM36C extends StatelessWidget {
  const DocumentImportHelpM36C({super.key,this.enabled=true});
  final bool enabled;
  static const homepage='https://worklife-tools.online/';
  @override Widget build(BuildContext context)=>Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
    const Text('File too large? Compress or split PDFs, or compress/resize images. Review the resulting file before importing it again. Do not share sensitive documents.'),
    TextButton.icon(onPressed:!enabled?null:()async{
      try{if(!await launchUrl(Uri.parse(homepage),mode:LaunchMode.externalApplication))throw StateError('Link unavailable');}
      catch(_){if(context.mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Open https://worklife-tools.online/ in your browser.')));}
    },icon:const Icon(Icons.open_in_new),label:const Text('Open WorkLife Tools')),
    const Text('External tools open separately. Campus Walk does not send files or account details.')
  ]);
}
