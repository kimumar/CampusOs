import 'dart:convert';
import 'package:crypto/crypto.dart';

/// Bounded completed-turn delivery; no partial reply is eligible for history.
/// Integrity is transport-only and does not certify academic accuracy.
class ChatDeliveryM43B {
  static const header = 'X-CW-Chat-Delivery';
  static const version = 'verified-turn-v1';
  static const contentType = 'application/x-ndjson';
  static const maxBytes = 256 * 1024;
  static const maxParts = 14;
  static Future<Map<String,dynamic>> read(Stream<List<int>> bytes, void Function() guard, void Function(int) progress) async {
    var total=0,seq=0;
    final answer=StringBuffer();
    Map<String,dynamic>? finalResult;
    String? digest;
    Stream<List<int>> bounded() async* {
      await for(final chunk in bytes){
        guard();total+=chunk.length;
        if(total>maxBytes)throw const FormatException('Chat response too large.');
        yield chunk;
      }
    }
    // Retain the newline: an incomplete last frame is not a valid terminal.
    var pending='';
    await for(final chunk in bounded().transform(utf8.decoder)){
      guard();pending+=chunk;
      var end=pending.indexOf('\n');
      while(end>=0){
        final line=pending.substring(0,end);pending=pending.substring(end+1);
        if(finalResult!=null||line.isEmpty)throw const FormatException('Unexpected chat frame.');
        final raw=jsonDecode(line);
        if(raw is! Map||raw['seq'] is! int||raw['seq']!=seq)throw const FormatException('Invalid chat frame sequence.');
        if(raw['kind']=='part'){
          final part=raw['text'];
          if(raw.length!=3||part is! String||part.isEmpty||part.runes.length>384||seq>=maxParts)throw const FormatException('Invalid chat response part.');
          answer.write(part);seq++;
          if(answer.length>10000)throw const FormatException('Chat answer too large.');
          guard();progress(seq);
        }else if(raw['kind']=='final'){
          final value=raw['result'],hash=raw['sha256'];
          if(raw.length!=4||seq==0||value is! Map||value.containsKey('answer')||value['generated'] is! bool||value['generated']==true&&value['verified']!=false||hash is! String||!RegExp(r'^[0-9a-f]{64}$').hasMatch(hash))throw const FormatException('Invalid final chat frame.');
          finalResult=Map<String,dynamic>.from(value);digest=hash;
        }else{throw const FormatException('Invalid chat frame kind.');}
        end=pending.indexOf('\n');
      }
    }
    guard();final complete=answer.toString();
    if(pending.isNotEmpty||finalResult==null||complete.runes.length>5000||sha256.convert(utf8.encode(complete)).toString()!=digest)throw const FormatException('Incomplete or invalid chat response. Nothing saved.');
    return {...finalResult,'answer':complete};
  }
}
