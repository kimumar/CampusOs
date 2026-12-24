import 'dart:typed_data';
import 'dart:ui' as ui;
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_image_m39a.dart';

Future<Uint8List> image({bool blank=false}) async {
  final recorder=ui.PictureRecorder(),canvas=ui.Canvas(recorder);
  canvas.drawRect(const ui.Rect.fromLTWH(0,0,256,256),ui.Paint()..color=const ui.Color(0xffffffff));
  if(!blank)canvas.drawRect(const ui.Rect.fromLTWH(20,20,100,100),ui.Paint()..color=const ui.Color(0xff000000));
  final picture=recorder.endRecording(),result=await picture.toImage(256,256);
  try{final data=(await result.toByteData(format:ui.ImageByteFormat.png))!;return data.buffer.asUint8List(data.offsetInBytes,data.lengthInBytes);}finally{result.dispose();picture.dispose();}
}
void main(){
  TestWidgetsFlutterBinding.ensureInitialized();
  test('bounded stream and preflight before read',() async {final bytes=await image();expect(await AcademicImageM39A.read(Stream.value(bytes),bytes.length,guard:(){}),bytes);var touched=false;Stream<List<int>> input()async*{touched=true;yield bytes;}await expectLater(AcademicImageM39A.read(input(),AcademicImageM39A.localCap+1,guard:(){}),throwsFormatException);expect(touched,false);});
  test('normalized crop, quality and cancellation',() async {final bytes=await image();final crop=await AcademicImageM39A.prepare(bytes,'whole',guard:(){});expect(crop.share.length,lessThanOrEqualTo(AcademicImageM39A.shareCap));expect(crop.local.length,lessThanOrEqualTo(AcademicImageM39A.localCap));expect(crop.poorQuality,false);expect((await AcademicImageM39A.prepare(await image(blank:true),'whole',guard:(){})).poorQuality,true);await expectLater(AcademicImageM39A.prepare(bytes,'whole',guard:()=>throw StateError('cancelled')),throwsStateError);});
  test('crop geometry and rejection',(){expect(AcademicImageM39A.cropRect(256,256,'center'),const ui.Rect.fromLTWH(64,64,128,128));expect(()=>AcademicImageM39A.cropRect(256,256,'bad'),throwsFormatException);});
}
