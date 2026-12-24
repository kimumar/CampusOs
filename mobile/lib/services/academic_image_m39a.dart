import 'dart:math' as math;
import 'dart:typed_data';
import 'dart:ui' as ui;
import 'bounded_image_r123.dart';
import 'document_image_bounds_r214.dart';
import 'document_storage_budget_m36a.dart';

/// A temporary student-selected crop, not a document store. Both representations
/// contain the same crop. The large one stays local for OCR; only [share] is
/// eligible for a separate, explicit image-generation authorization.
class PreparedAcademicImageM39A {
  final Uint8List local, share;
  final bool poorQuality;
  const PreparedAcademicImageM39A(this.local,this.share,this.poorQuality);
}

class AcademicImageM39A {
  static const localCap=3*1024*1024, shareCap=256*1024;
  static const crops={'whole':'Whole image','center':'Center half','top':'Top half','bottom':'Bottom half','left':'Left half','right':'Right half'};
  static Future<Uint8List> read(Stream<List<int>>? stream,int size,{required void Function() guard}) async {
    guard();DocumentStorageBudgetM36A.checkImportSize(size,false);
    if(stream==null)throw const FormatException('Image stream unavailable. Select the image again.');
    final bytes=await boundedImageR123(stream.map((chunk){guard();return chunk;}),localCap);
    guard();if(bytes.length!=size)throw const FormatException('Image size changed. Select the image again.');
    DocumentImageBoundsR214.validateForDecode(bytes);return bytes;
  }
  static ui.Rect cropRect(int w,int h,String crop){
    if(w<1||h<1||!crops.containsKey(crop))throw const FormatException('Invalid image crop.');
    final x=w.toDouble(),y=h.toDouble();
    return switch(crop){'center'=>ui.Rect.fromLTWH(x/4,y/4,x/2,y/2),'top'=>ui.Rect.fromLTWH(0,0,x,y/2),'bottom'=>ui.Rect.fromLTWH(0,y/2,x,y/2),'left'=>ui.Rect.fromLTWH(0,0,x/2,y),'right'=>ui.Rect.fromLTWH(x/2,0,x/2,y),_=>ui.Rect.fromLTWH(0,0,x,y)};
  }
  static bool poor(Uint8List rgba,int w,int h){
    if(w<48||h<48||math.max(w,h)<96||rgba.length!=w*h*4)return true;
    double sum=0,squares=0,lo=255,hi=0;final n=w*h;
    for(var i=0;i<rgba.length;i+=4){final value=(rgba[i]*299+rgba[i+1]*587+rgba[i+2]*114)/1000;sum+=value;squares+=value*value;lo=math.min(lo,value);hi=math.max(hi,value);}
    return hi-lo<12||squares/n-(sum/n)*(sum/n)<9;
  }
  static Future<PreparedAcademicImageM39A> prepare(Uint8List bytes,String crop,{required void Function() guard}) async {
    guard();DocumentImageBoundsR214.validateForDecode(bytes);
    final buffer=await ui.ImmutableBuffer.fromUint8List(bytes);
    ui.ImageDescriptor? descriptor;ui.Codec? codec;ui.Image? source;
    try{
      guard();final d=descriptor=await ui.ImageDescriptor.encoded(buffer);guard();
      if(d.width<1||d.height<1||d.width>6000||d.height>6000||d.width*d.height>16000000)throw const FormatException('Image dimensions exceed the safe decode limit.');
      final scale=math.min(1.0,1800/math.max(d.width,d.height));
      final c=codec=await d.instantiateCodec(targetWidth:math.max(1,(d.width*scale).round()),targetHeight:math.max(1,(d.height*scale).round()));guard();
      if(c.frameCount!=1)throw const FormatException('Choose a still JPEG or PNG image.');
      source=(await c.getNextFrame()).image;guard();
      final src=source, rect=cropRect(src.width,src.height,crop);
      Future<(Uint8List,bool)> encode(int edge,bool checkQuality) async {
        guard();final scale=math.min(1.0,edge/math.max(rect.width,rect.height));final w=math.max(1,(rect.width*scale).round()),h=math.max(1,(rect.height*scale).round());
        final recorder=ui.PictureRecorder(),canvas=ui.Canvas(recorder);final dest=ui.Rect.fromLTWH(0,0,w.toDouble(),h.toDouble());
        canvas.drawRect(dest,ui.Paint()..color=const ui.Color(0xffffffff));canvas.drawImageRect(src,rect,dest,ui.Paint()..filterQuality=ui.FilterQuality.medium);
        final picture=recorder.endRecording();ui.Image? result;
        try{final out=result=await picture.toImage(w,h);guard();final data=await out.toByteData(format:ui.ImageByteFormat.png);guard();if(data==null)throw const FormatException('Image preparation failed.');
          var isPoor=false;if(checkQuality){final pixels=await out.toByteData(format:ui.ImageByteFormat.rawRgba);guard();isPoor=pixels==null||poor(pixels.buffer.asUint8List(pixels.offsetInBytes,pixels.lengthInBytes),w,h);}
          return (data.buffer.asUint8List(data.offsetInBytes,data.lengthInBytes),isPoor);
        }finally{result?.dispose();picture.dispose();}
      }
      Uint8List? local,share;bool poorQuality=true;
      for(final edge in [1800,1400,1000,720,512]){final result=await encode(edge,false);if(result.$1.length<=localCap){local=result.$1;break;}}
      for(final edge in [512,448,384,320,256]){final result=await encode(edge,true);if(result.$1.length<=shareCap){share=result.$1;poorQuality=result.$2;break;}}
      guard();if(local==null||share==null)throw const FormatException('Image is too complex. Select a smaller relevant crop or type the relevant text.');
      return PreparedAcademicImageM39A(local,share,poorQuality);
    }finally{source?.dispose();codec?.dispose();descriptor?.dispose();buffer.dispose();}
  }
}
