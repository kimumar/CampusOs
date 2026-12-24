import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../widgets/feature_help_m01.dart';

/// Typed, bounded local canvas. Never parses model-provided SVG/HTML or loads URLs.
class AcademicVisualR182 {
  static const colors={'ink':Color(0xff20242b),'muted':Color(0xff606770),'accent':Color(0xff7953aa),'paper':Color(0xffffffff),'blue':Color(0xff326da8),'green':Color(0xff25764c),'red':Color(0xffb94343),'gold':Color(0xffb38b28)};
  static const fields={'line':['x1','y1','x2','y2'],'arrow':['x1','y1','x2','y2'],'rect':['x','y','width','height'],'circle':['x','y','radius'],'ellipse':['x','y','rx','ry'],'polyline':['points'],'polygon':['points'],'text':['x','y','text']};
  static bool keys(Map v,List<String> names)=>v.length==names.length&&names.every(v.containsKey);
  static double number(Object? v,num max){if(v is! num||!v.isFinite||v<0||v>max)throw const FormatException('Invalid coordinate.');return v.toDouble();}
  // Explicit Unicode 15.1 Cc/Cf/Cs ranges, plus line/paragraph separators and
  // noncharacters. Walk UTF-16 ourselves so a lone surrogate cannot be replaced
  // by U+FFFD before validation. Keep ordinary astral mathematical symbols.
  static const _unsafeRanges=<List<int>>[[0,0x1f],[0x7f,0x9f],[0xad,0xad],[0x600,0x605],[0x61c,0x61c],[0x6dd,0x6dd],[0x70f,0x70f],[0x890,0x891],[0x8e2,0x8e2],[0x180e,0x180e],[0x200b,0x200f],[0x2028,0x202e],[0x2060,0x2064],[0x2066,0x206f],[0xd800,0xdfff],[0xfdd0,0xfdef],[0xfeff,0xfeff],[0xfff9,0xfffb],[0x110bd,0x110bd],[0x110cd,0x110cd],[0x13430,0x1343f],[0x1bca0,0x1bca3],[0x1d173,0x1d17a],[0xe0001,0xe0001],[0xe0020,0xe007f]];
  static bool _safeLabel(String value){
    final units=value.codeUnits;
    for(var i=0;i<units.length;i++){
      var cp=units[i];
      if(cp>=0xd800&&cp<=0xdbff){if(i+1>=units.length||units[i+1]<0xdc00||units[i+1]>0xdfff)return false;cp=0x10000+((cp-0xd800)<<10)+(units[++i]-0xdc00);}
      else if(cp>=0xdc00&&cp<=0xdfff){return false;}
      if(cp==0x3c||cp==0x3e||(cp&0xffff)>=0xfffe||_unsafeRanges.any((r)=>cp>=r[0]&&cp<=r[1]))return false;
    }
    return !value.contains('://');
  }
  static String label(Object? v,int max){if(v is! String||v.trim().isEmpty||v.trim().runes.length>max||!_safeLabel(v))throw const FormatException('Invalid visual label.');return v.trim();}
  static List<String> describe(Object? raw){
    final d=validate(raw);final items=<String>['Canvas ${d['width']} by ${d['height']}; coordinates from top left.'];
    for(final o in d['objects'] as List){final kind=o['kind'] as String;
      if(kind=='text'){items.add("${o['text']} (at ${o['x']}, ${o['y']}; ${o['color']})");}
      else {final values=fields[kind]!.map((f)=>'$f ${o[f]}').join('; ');items.add("$kind (${o['color']}): $values");}
    }
    return items;
  }
  static Map<String,dynamic> validate(Object? raw){
    if(raw is! Map||!(keys(raw,['version','title','width','height','objects'])||keys(raw,['version','title','width','height','objects','description']))||raw['version'] is! int||raw['version']!=1||raw['width'] is! int||raw['height'] is! int)throw const FormatException('Invalid drawing.');
    final w=raw['width'] as int,h=raw['height'] as int,objects=raw['objects'];
    if(w<64||w>2048||h<64||h>2048||objects is! List||objects.isEmpty||objects.length>128)throw const FormatException('Drawing bounds.');
    final out=<Map<String,dynamic>>[];var pointCount=0,chars=0;
    for(final o in objects){
      if(o is! Map||o['kind'] is! String||!fields.containsKey(o['kind'])||!colors.containsKey(o['color']))throw const FormatException('Invalid primitive.');
      final k=o['kind'] as String,f=fields[k]!;if(!keys(o,['kind','color',...f]))throw const FormatException('Invalid fields.');
      final v=<String,dynamic>{'kind':k,'color':o['color']};
      for(final a in f){if(a=='text'){v[a]=label(o[a],120);chars+=(v[a] as String).runes.length;}
        else if(a=='points'){final p=o[a];if(p is! List||p.length<(k=='polygon'?3:2)||p.length>64)throw const FormatException('Invalid points.');pointCount+=p.length;v[a]=p.map((e){if(e is! List||e.length!=2)throw const FormatException('Invalid point.');return [number(e[0],w),number(e[1],h)];}).toList();}
        else{v[a]=number(o[a],['x','x1','x2','width','rx'].contains(a)?w:['y','y1','y2','height','ry'].contains(a)?h:math.min(w,h));}}
      if(k=='rect'&&(v['width']==0||v['height']==0||v['x']+v['width']>w||v['y']+v['height']>h))throw const FormatException('Rectangle bounds.');
      if(k=='circle'||k=='ellipse'){final rx=v['radius']??v['rx'],ry=v['radius']??v['ry'];if(rx==0||ry==0||v['x']-rx<0||v['x']+rx>w||v['y']-ry<0||v['y']+ry>h)throw const FormatException('Shape bounds.');}if(k=='arrow'){final dx=(v['x2'] as double)-(v['x1'] as double),dy=(v['y2'] as double)-(v['y1'] as double),len=math.sqrt(dx*dx+dy*dy);if(len<12)throw const FormatException('Arrow too short.');final ux=dx/len,uy=dy/len;out.add({...v,'kind':'line'});for(final sign in [-1,1]){out.add({'kind':'line','color':v['color'],'x1':number(v['x2']-10*ux+sign*4*uy,w),'y1':number(v['y2']-10*uy-sign*4*ux,h),'x2':v['x2'],'y2':v['y2']});}}else{out.add(v);}
    }
    if(out.length>128||pointCount>1024||chars>4096)throw const FormatException('Drawing complexity.');
    return {'version':1,'title':label(raw['title'],120),'width':w,'height':h,'objects':out,if(raw.containsKey('description'))'description':label(raw['description'],2048)};
  }
}
class AcademicVisualPreviewR182 extends StatelessWidget {
  final Map<String,dynamic> drawing;
  final String? notice;
  const AcademicVisualPreviewR182({super.key,required this.drawing,this.notice});
  @override Widget build(BuildContext context){final d=AcademicVisualR182.validate(drawing);final content=Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[const FeatureHelpM01(feature:'Academic visual',steps:['Read the title and explanation.','Review labels and relationships in the diagram.','Check the illustration against your course material.']),Text(d['title'] as String,style:Theme.of(context).textTheme.titleMedium),const SizedBox(height:8),Semantics(image:true,label:[d['title'],d['description']].whereType<String>().join('. '),child:AspectRatio(aspectRatio:(d['width'] as int)/(d['height'] as int),child:InteractiveViewer(maxScale:4,child:CustomPaint(painter:_VisualPainter(d))))),if(d['description'] is String)Text(d['description'] as String),ExpansionTile(title:const Text('Read diagram details'),children:[for(final item in AcademicVisualR182.describe(drawing))ListTile(title:SelectableText(item))]),Text(notice??'Educational concept only, not a certified design or clinical illustration. Preview is temporary.')]);return LayoutBuilder(builder:(context,constraints)=>constraints.hasBoundedHeight?SingleChildScrollView(child:content):content);}
}
class _VisualPainter extends CustomPainter {
  final Map<String,dynamic> d;
  _VisualPainter(this.d);
  @override void paint(Canvas canvas,Size size){
    final w=(d['width'] as int).toDouble(),h=(d['height'] as int).toDouble();
    canvas.save();canvas.scale(size.width/w,size.height/h);canvas.clipRect(Rect.fromLTWH(0,0,w,h));canvas.drawColor(Colors.white,BlendMode.src);
    for(final o in d['objects'] as List){final k=o['kind'] as String,c=AcademicVisualR182.colors[o['color']]!;
      final p=Paint()..color=c..style=PaintingStyle.stroke..strokeWidth=2;
      double n(String key)=>(o[key] as num).toDouble();
      if(k=='line'){canvas.drawLine(Offset(n('x1'),n('y1')),Offset(n('x2'),n('y2')),p);}
      else if(k=='rect'){canvas.drawRect(Rect.fromLTWH(n('x'),n('y'),n('width'),n('height')),p);}
      else if(k=='circle'){canvas.drawCircle(Offset(n('x'),n('y')),n('radius'),p);}
      else if(k=='ellipse'){canvas.drawOval(Rect.fromCenter(center:Offset(n('x'),n('y')),width:n('rx')*2,height:n('ry')*2),p);}
      else if(k=='polygon'||k=='polyline'){final points=o['points'] as List;final path=Path();for(var i=0;i<points.length;i++){final q=points[i] as List;final x=(q[0] as num).toDouble(),y=(q[1] as num).toDouble();if(i==0){path.moveTo(x,y);}else{path.lineTo(x,y);}}if(k=='polygon')path.close();canvas.drawPath(path,p);}
      else if(k=='text'){final text=TextPainter(text:TextSpan(text:o['text'] as String,style:TextStyle(color:c,fontSize:14)),textDirection:TextDirection.ltr,maxLines:1)..layout(maxWidth:w);text.paint(canvas,Offset(n('x'),n('y')-text.height));text.dispose();}
    }canvas.restore();
  }
  @override bool shouldRepaint(covariant _VisualPainter old)=>old.d!=d;
}
