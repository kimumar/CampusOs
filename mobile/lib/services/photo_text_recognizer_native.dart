import 'dart:io';
import 'package:flutter/foundation.dart';
import 'bounded_image_r123.dart';
import 'document_image_bounds_r214.dart';
import 'package:google_mlkit_text_recognition/google_mlkit_text_recognition.dart';

class PhotoTextRecognizer {
  static final _temporary=Directory('${Directory.systemTemp.path}/cw-material-ocr-r214');
  static Future<void>? _cleanup;
  static Future<void> _tail=Future<void>.value();
  // Process death can interrupt finally. Clean the dedicated app-private
  // temporary directory before opening the library or beginning the first OCR.
  static Future<void> cleanupStaleImports()=>_cleanup??=()async{if(await _temporary.exists())await _temporary.delete(recursive:true);}();
  static Future<String> extractFromBytes(Uint8List bytes,String extension,{void Function()? guard}){
    guard?.call();if(DocumentImageBoundsR214.validateForDecode(bytes)!=extension)throw const FormatException('Invalid image.');
    final result=_tail.then((_)async{guard?.call();await cleanupStaleImports();guard?.call();if(await _temporary.exists())await _temporary.delete(recursive:true);await _temporary.create(recursive:true);
      try{guard?.call();final file=File('${_temporary.path}/source.$extension');await file.writeAsBytes(bytes,flush:true);guard?.call();final text=await _recognizePath(file.path);guard?.call();return text;}finally{if(await _temporary.exists())await _temporary.delete(recursive:true);}
    });_tail=result.then<void>((_) {},onError:(Object _,StackTrace _){});return result;
  }
  static Future<String> extractFromPath(String path) async {
    final file=File(path),size=await File(path).length();if(size<=0||size>3*1024*1024)throw const FormatException('Image exceeds 3 MiB. Compress or resize it first.');
    final bytes=await boundedImageR123(file.openRead(),3*1024*1024);if(bytes.length!=size)throw const FormatException('Image changed while reading.');
    return extractFromBytes(bytes,DocumentImageBoundsR214.validateForDecode(bytes));
  }
  static Future<String> _recognizePath(String path) async {
    if (defaultTargetPlatform != TargetPlatform.android &&
        defaultTargetPlatform != TargetPlatform.iOS) {
      throw UnsupportedError('Photo OCR requires an installed Android or iOS app.');
    }
    final recognizer = TextRecognizer(script: TextRecognitionScript.latin);
    try {
      final result = await recognizer.processImage(InputImage.fromFilePath(path));
      final text = result.text.trim();
      if(text.length>30000)throw const FormatException('Extracted notes exceed the supported 30,000 characters. Select a smaller section.');
      if (text.isEmpty) {
        throw const FormatException('No readable text detected. Try clearer lighting or type your notes.');
      }
      return text;
    } finally {
      await recognizer.close();
    }
  }
}
