import 'dart:async';
import 'dart:io';
import 'package:campusos_mobile/services/academic_image_m39a.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:file_picker/file_picker.dart';
import 'package:campusos_mobile/services/assistant_platform_m43c.dart';
import 'package:campusos_mobile/services/chat_vault_r161.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const channel = MethodChannel('campuswalk/device054');
  final messenger = TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  tearDown(() { debugDefaultTargetPlatformOverride=null; messenger.setMockMethodCallHandler(channel,null); });
  test('bounded chronological windows retain every original turn', () {
    final all=List.generate(105,(i)=>i);
    final latest=AssistantPageM43C.window(all,0,pageSize:20,newestFirst:true);
    expect(latest.items,List.generate(20,(i)=>i+85));
    expect(latest.pageCount,6);
    final earlier=AssistantPageM43C.window(all,99,pageSize:20,newestFirst:true);
    expect(earlier.page,5);expect(earlier.items,[0,1,2,3,4]);
    expect([for(var p=5;p>=0;p--) ...AssistantPageM43C.window(all,p,pageSize:20,newestFirst:true).items],all);
    expect(AssistantPageM43C.window(<int>[],999,pageSize:30).items,isEmpty);
    expect(AssistantPageM43C.window(all,-1,pageSize:30).items,all.take(30));
    expect(()=>AssistantPageM43C.window(all,0,pageSize:100),throwsArgumentError);
  });
  test('iOS storage guard is explicit and Android uses its existing backup policy', () async {
    final calls=<MethodCall>[];
    messenger.setMockMethodCallHandler(channel,(call) async { calls.add(call); return true; });
    debugDefaultTargetPlatformOverride=TargetPlatform.android;
    await AssistantPlatformM43C.protectLocalRecords();expect(calls,isEmpty);
    debugDefaultTargetPlatformOverride=TargetPlatform.iOS;
    await AssistantPlatformM43C.protectLocalRecords();expect(calls.single.method,'protectLocalRecords');expect(calls.single.arguments,isNull);
    messenger.setMockMethodCallHandler(channel,(_) async=>false);
    await expectLater(AssistantPlatformM43C.protectLocalRecords(),throwsStateError);
    messenger.setMockMethodCallHandler(channel,(_) async=>throw PlatformException(code:'DEVICE_KEY'));
    await expectLater(AssistantPlatformM43C.protectLocalRecords(),throwsA(isA<PlatformException>()));
  });
  test('picker prefers supplied stream; missing bytes never synthesize content', () async {
    final stream=Stream<List<int>>.value([1,2,3]);
    final f=PlatformFile(name:'photo.png',size:3,readStream:stream);
    expect(AssistantPlatformM43C.selectedImageStream(f),same(stream));
    expect(await AssistantPlatformM43C.selectedImageStream(f)!.first,[1,2,3]);
    expect(AssistantPlatformM43C.selectedImageStream(PlatformFile(name:'photo.png',size:3)),isNull);
  });
  test('native cached file fallback uses the existing bounded validator', () async {
    final directory=await Directory.systemTemp.createTemp('cw-m43c-test-');
    try {
      final file=await File('${directory.path}/image.png').writeAsBytes([1,2,3]);
      debugDefaultTargetPlatformOverride=TargetPlatform.iOS;
      final picked=PlatformFile(name:'image.png',size:3,path:file.path);
      expect(await AssistantPlatformM43C.selectedImageStream(picked)!.expand((chunk)=>chunk).toList(),[1,2,3]);
      await expectLater(AcademicImageM39A.read(AssistantPlatformM43C.selectedImageStream(picked),picked.size,guard:(){}),throwsFormatException);
      final missing=PlatformFile(name:'image.png',size:2,path:file.path);
      await expectLater(AcademicImageM39A.read(AssistantPlatformM43C.selectedImageStream(missing),missing.size,guard:(){}),throwsFormatException);
    } finally { await directory.delete(recursive:true); }
  });
  test('window selection does not mutate or disclose premium placeholders', () {
    const account='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', id='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
    var s=ChatHistoryR161.create(ChatHistoryR161.empty(account),id,'Career',0);
    s=ChatHistoryR161.append(s,id,{'question':'My jobs','answer':ChatHistoryR161.careerPlaceholder,'intent':'gigs','destination':'gigs','premium':true,'generated':false,'minutes':null,'created':1},1);
    final before=ChatHistoryR161.size(s);
    final turns=(ChatHistoryR161.chat(s,id)['turns'] as List).cast<Map<String,dynamic>>();
    expect(AssistantPageM43C.window(turns,0,pageSize:20,newestFirst:true).items.single['answer'],ChatHistoryR161.careerPlaceholder);
    expect(ChatHistoryR161.size(s),before);
  });
}
