import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_visual_m40a.dart';
import 'package:campusos_mobile/screens/visual_preview_r182.dart';
void main(){
 final rows=jsonDecode(File('../scripts/fixtures/supplied_charts_r325.json').readAsStringSync()) as List;
 for(final row in rows){test('Supplied chart ${row['q']}',(){final q=row['q'] as String,r=AcademicVisualM40A.build(q,plus:true)!;expect(AcademicVisualM40A.build(q)?['status'],'restricted');if(row['denied']==true){expect(r['status'],'unsupported');expect(r['drawing'],isNull);return;}expect(r['status'],'ok');expect(r['chartType'],row['type']);expect(r['values'],row['values']);if(row['points']!=null)expect(r['points'],row['points']);final d=AcademicVisualR182.validate(r['drawing']),o=d['objects'] as List;expect(o.length,lessThanOrEqualTo(128));expect(r['summary'],isNotEmpty);if(row['blueLines']!=null)expect(o.where((x)=>x['kind']=='line'&&x['color']=='blue').length,row['blueLines']);if(row['blueDots']!=null)expect(o.where((x)=>x['kind']=='circle'&&x['color']=='blue').length,row['blueDots']);if(row['polygons']!=null)expect(o.where((x)=>x['kind']=='polygon').length,row['polygons']);if(row['label']!=null)expect(o.any((x)=>x['kind']=='text'&&x['text']==row['label']),isTrue);});}
}
