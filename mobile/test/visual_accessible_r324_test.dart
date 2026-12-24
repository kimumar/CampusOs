import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/screens/visual_preview_r182.dart';
void main(){
 final spec=<String,dynamic>{'version':1,'title':'Force','width':300,'height':200,'objects':[{'kind':'text','color':'ink','x':20,'y':30,'text':'Force & mass'},{'kind':'circle','color':'blue','x':100,'y':100,'radius':20}]};
 test('accessible typed labels and geometry',(){final d=AcademicVisualR182.describe(spec);expect(d[1],contains('Force & mass'));expect(d[2],contains('radius 20'));});
 test('reject unsafe labels',(){final invalid={...spec,'title':'<script>'};expect(()=>AcademicVisualR182.describe(invalid),throwsFormatException);});
}
