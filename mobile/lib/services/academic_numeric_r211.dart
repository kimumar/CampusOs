import 'dart:math' as math;
import 'dart:convert';

/// Device-local scalar adapter for Logical AI. Uses platform primitives, not
/// executable user code. Grammar matches the browser conformance vectors.
class AcademicNumericR211 {
  static const _limit=1e100;
  static const _num=r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?';
  static final _signed=RegExp('^[+-]?$_num\$');
  static Never _fail()=>throw const FormatException('Unsupported or undefined calculation');
  static double _bound(num n)=>n.isFinite&&n.abs()<=_limit?n.toDouble():_fail();
  // scale, length, mass, time, current (SI). Case-sensitive symbols.
  static const _units=<String,List<num>>{'m':[1,1,0,0,0,0,0],'km':[1000,1,0,0,0,0,0],'cm':[0.01,1,0,0,0,0,0],'mm':[0.001,1,0,0,0,0,0],'s':[1,0,0,1,0,0,0],'min':[60,0,0,1,0,0,0],'h':[3600,0,0,1,0,0,0],'kg':[1,0,1,0,0,0,0],'g':[0.001,0,1,0,0,0,0],'mg':[0.000001,0,1,0,0,0,0],'L':[0.001,3,0,0,0,0,0],'mL':[0.000001,3,0,0,0,0,0],'N':[1,1,1,-2,0,0,0],'J':[1,2,1,-2,0,0,0],'W':[1,2,1,-3,0,0,0],'Pa':[1,-1,1,-2,0,0,0],'Hz':[1,0,0,-1,0,0,0],'A':[1,0,0,0,1,0,0],'C':[1,0,0,1,1,0,0],'V':[1,2,1,-3,-1,0,0],'ohm':[1,2,1,-3,-2,0,0],'K':[1,0,0,0,0,1,0],'mol':[1,0,0,0,0,0,1],'mmol':[0.001,0,0,0,0,0,1],'kPa':[1000,-1,1,-2,0,0,0],'MPa':[1000000,-1,1,-2,0,0,0],'kJ':[1000,2,1,-2,0,0,0],'kW':[1000,2,1,-3,0,0,0],'mA':[0.001,0,0,0,1,0,0]};
  static (double,List<int>) _quantity(String text){
    if(text.isEmpty||text.length>80)_fail();double scale=1;final d=[0,0,0,0,0,0];int pos=0,sign=1,count=0;
    final re=RegExp(r'([A-Za-z]+)(?:\^(-?[0-9]+))?');
    while(pos<text.length){final m=re.matchAsPrefix(text,pos);if(m==null||!_units.containsKey(m[1])||++count>12)_fail();final u=_units[m[1]]!;final p=sign*(int.tryParse(m[2]??'1')??999);if(p< -6||p>6)_fail();scale=_bound(scale*math.pow(u[0],p));if(scale==0)_fail();for(var i=0;i<6;i++){d[i]+=u[i+1].toInt()*p;}pos=m.end;if(pos==text.length)break;final op=text[pos++];if(pos==text.length||(op!='*'&&op!='/'))_fail();sign=op=='/'?-1:1;}
    return (scale,d);
  }
  static bool _same((double,List<int>) a,(double,List<int>) b){for(var i=0;i<6;i++){if(a.$2[i]!=b.$2[i])return false;}return true;}
  static double _expression(String source,Map<String,double> bindings,{bool strict=false}){
    double checked(num v){final n=_bound(v);if(strict&&n!=0&&n.abs()<1e-100)_fail();return n;}
    int pos=0,tokens=0;final token=RegExp('$_num|[A-Za-z][A-Za-z0-9_]*|[()+*/%^\\-]');String current='';
    void next(){while(pos<source.length&&(source[pos]==' '||source[pos]=='\t')){pos++;}if(pos==source.length){current='';return;}final m=token.matchAsPrefix(source,pos);if(m==null||++tokens>80)_fail();current=m[0]!;pos=m.end;}
    final functions=<String,num Function(double)>{'sqrt':math.sqrt,'abs':(v)=>v.abs(),'sin':math.sin,'cos':math.cos,'tan':math.tan,'ln':math.log,'log':math.log,'log10':(v)=>math.log(v)/math.ln10,'exp':math.exp,'floor':(v)=>v.floorToDouble(),'ceil':(v)=>v.ceilToDouble()};
    const prec={'+':1,'-':1,'*':2,'/':2,'%':2,'^':4};
    late double Function(int,int) expr;
    double atom(int depth){if(depth>16)_fail();final t=current;if(t=='+'||t=='-'){next();final v=expr(3,depth+1);return _bound(t=='-'?-v:v);}if(t=='('){next();final v=expr(0,depth+1);if(current!=')')_fail();next();return v;}if(t.isEmpty)_fail();next();if(_signed.hasMatch(t))return strict?_quantityLiteral(t):_bound(double.parse(t));if(functions.containsKey(t)&&current=='('){next();final v=expr(0,depth+1);if(current!=')')_fail();next();final result=checked(functions[t]!(v));if(strict&&t=='exp'&&result==0)_fail();return result;}if(bindings.containsKey(t))return checked(bindings[t]!);if(t=='pi')return math.pi;if(t=='e')return math.e;return _fail();}
    expr=(int min,int depth){if(depth>16)_fail();var v=atom(depth);while(prec.containsKey(current)&&prec[current]!>=min){final op=current,p=prec[current]!;next();final rhs=expr(p+(op=='^'?0:1),depth+1);if((op=='/'||op=='%')&&rhs==0)_fail();if(op=='^'&&rhs.abs()>100)_fail();if(strict&&op=='^'&&v==0&&rhs==0)_fail();final result=checked(switch(op){'+'=>v+rhs,'-'=>v-rhs,'*'=>v*rhs,'/'=>v/rhs,'%'=>(v.remainder(rhs)!=0&&((v.remainder(rhs)<0)!=(rhs<0))?v.remainder(rhs)+rhs:v.remainder(rhs)),_=>math.pow(v,rhs)});if(strict&&{'*','/','^'}.contains(op)&&v!=0&&rhs!=0&&result==0)_fail();v=result;}return v;};
    next();final value=expr(0,0);if(current.isNotEmpty)_fail();return value;
  }
  // Extend the existing bounded numeric contract; no arbitrary execution.
  static const _algDec=r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)';
  static final _algTerm=RegExp('([+-]?)(?:($_algDec)\\*?x(?:\\^([012]))?|x(?:\\^([012]))?|($_algDec))');
  static double _algNumber(Object? n)=>n is num&&n.isFinite&&n.abs()<=1e12&&(n==0||n.abs()>=1e-12)?n.toDouble():_fail();
  static double _algLiteral(String text){final v=_algNumber(double.parse(text));if(v==0&&RegExp(r'[1-9]').hasMatch(text.split(RegExp(r'[eE]')).first))_fail();return v;}
  static double _sum(Iterable<double> values){double total=0,correction=0;for(final v in values){final t=total+v;correction+=total.abs()>=v.abs()?(total-t)+v:(v-t)+total;total=t;}return _bound(total+correction);}
  static List<double> _polynomial(String text){if(RegExp(r'[0-9.]\s+[0-9.]').hasMatch(text))_fail();text=text.replaceAll(RegExp(r'\s+'),'');int pos=0,count=0;final c=<List<double>>[[],[],[]];while(pos<text.length){final m=_algTerm.matchAsPrefix(text,pos);if(m==null||++count>24||(pos>0&&m[1]!.isEmpty))_fail();final k=int.parse(m[3]??m[4]??(m[5]!=null?'0':'1'));c[k].add((m[1]=='-'?-1.0:1.0)*_algLiteral(m[2]??m[5]??'1'));pos=m.end;}if(count==0)_fail();return c.map(_sum).toList();}
  static Map<String,dynamic>? _algebra(String q){
    final alg=RegExp(r'^(solve|simplify)\s+([xX0-9.+\-].*)$',caseSensitive:false).firstMatch(q),stats=RegExp(r'^(mean|median|mode|range|sum|population variance|sample variance|population standard deviation|sample standard deviation)\s+of\s+([\[+\-0-9.].*)$',caseSensitive:false).firstMatch(q),matrix=RegExp(r'^matrix (add|subtract|multiply|transpose|determinant)\s+(\[.*)$',caseSensitive:false).firstMatch(q);
    if(alg==null&&stats==null&&matrix==null)return null;
    Map<String,dynamic> ok(String kind,Object values)=>{'status':'ok','kind':kind,'values':values};
    Map<String,dynamic> scalar(String kind,double value)=>{'status':'ok','kind':kind,'value':_bound(value)};
    try{if(q.length>300)_fail();
      if(alg!=null){final op=alg[1]!.toLowerCase(),parts=alg[2]!.toLowerCase().split('=');if(parts.length!=(op=='solve'?2:1))_fail();final coeff=_polynomial(parts[0]);if(op=='simplify')return ok('polynomial',coeff);final r=_polynomial(parts[1]);final c=_bound(coeff[0]-r[0]),b=_bound(coeff[1]-r[1]),a=_bound(coeff[2]-r[2]);if(a==0){if(b==0)return {'status':c==0?'all_real':'no_real'};return ok('roots',[_bound(-c/b)]);}final d=b*b-4*a*c,scale=b*b+(4*a*c).abs();if(d!=0&&d.abs()<=1e-14*scale)_fail();if(d<0)return {'status':'no_real'};if(d==0)return ok('roots',[_bound(-b/(2*a))]);final t=-.5*(b+(b>=0?1:-1)*math.sqrt(d));return ok('roots',[_bound(t/a),_bound(c/t)]..sort());}
      if(stats!=null){final op=stats[1]!.toLowerCase();var text=stats[2]!.trim();if(text.startsWith('[')&&text.endsWith(']'))text=text.substring(1,text.length-1);final rows=text.split(',');if(rows.length>32||rows.any((v)=>!_signed.hasMatch(v.trim())))_fail();final v=rows.map((x)=>_algLiteral(x.trim())).toList()..sort();final n=v.length,total=_sum(v),mean=total/n;if(op=='mode'){final counts=<double,int>{};for(final x in v){counts[x]=(counts[x]??0)+1;}final m=counts.values.reduce((a,b)=>a>b?a:b);return ok('modes',m>1?counts.entries.where((e)=>e.value==m).map((e)=>e.key).toList():<double>[]);}double value;if(op=='mean'){value=mean;}else if(op=='sum'){value=total;}else if(op=='median'){value=(v[(n-1)~/2]+v[n~/2])/2;}else if(op=='range'){value=v.last-v.first;}else{final divisor=n-(op.startsWith('sample')?1:0);if(divisor<1)_fail();value=_sum(v.map((x)=>(x-mean)*(x-mean)))/divisor;if(op.endsWith('deviation'))value=math.sqrt(value);}return scalar(op,value);}
      final mm=matrix!;final op=mm[1]!.toLowerCase(),parts=mm[2]!.split(RegExp(r'\s+by\s+',caseSensitive:false));if(parts.length!=(const ['transpose','determinant'].contains(op)?1:2))_fail();
      List<List<double>> mat(String s){for(final t in RegExp(_num).allMatches(s)){_algLiteral(t[0]!);}final v=jsonDecode(s);if(v is! List||v.isEmpty||v.length>3||v.any((row)=>row is! List||row.isEmpty||row.length>3||row.length!=(v.first as List).length))_fail();return v.map((row)=>(row as List).map(_algNumber).toList()).toList();}
      final a=mat(parts[0]),m=a.length,n=a[0].length;List<List<double>> out;
      if(op=='transpose'){out=List.generate(n,(j)=>List.generate(m,(i)=>a[i][j]));}else if(op=='determinant'){if(m!=n)_fail();double det(List<List<double>> v)=>v.length==1?v[0][0]:_sum(List.generate(v.length,(i)=>(i.isOdd?-1.0:1.0)*v[0][i]*det(v.skip(1).map((row)=>[for(var j=0;j<row.length;j++)if(j!=i)row[j]]).toList())));return scalar(op,det(a));}else{final b=mat(parts[1]);if(op=='multiply'){if(n!=b.length)_fail();out=List.generate(m,(i)=>List.generate(b[0].length,(j)=>_sum(List.generate(n,(k)=>a[i][k]*b[k][j]))));}else{if(m!=b.length||n!=b[0].length)_fail();out=List.generate(m,(i)=>List.generate(n,(j)=>a[i][j]+(op=='add'?1:-1)*b[i][j]));}}return ok('matrix',out.map((row)=>row.map(_bound).toList()).toList());
    } on FormatException {return {'status':'unsupported'};} on ArgumentError {return {'status':'unsupported'};} on TypeError {return {'status':'unsupported'};}
  }
  static String _algebraMessage(Map<String,dynamic> r){if(r['status']=='all_real')return 'Within supported numerical precision, every real x satisfies this equation.';if(r['status']=='no_real')return 'No real solution in the supported numerical polynomial domain.';String fmt(num n)=>double.parse(n.toDouble().toStringAsPrecision(10)).toString();final k=r['kind'],v=r['values'];String body;if(k=='polynomial'){final values=v as List;body=[for(var i=0;i<values.length;i++)if(values[i]!=0)'(${fmt(values[i] as num)})${i==0?'':i==1?'*x':'*x^2'}'].join(' + ');if(body.isEmpty)body='0';}else if(k=='roots'){body='x = ${(v as List).map((x)=>fmt(x as num)).join(', ')}';}else if(k=='modes'){body=(v as List).isEmpty?'No repeated mode':v.map((x)=>fmt(x as num)).join(', ');}else if(k=='matrix'){body='[${(v as List).map((row)=>'[${(row as List).map((x)=>fmt(x as num)).join(', ')}]').join(', ')}]';}else{body='$k: ${fmt(r['value'] as num)}';}return 'Approximate result: $body. Bounded numerical calculation; not a symbolic proof.';}
  // M37C: numerical methods use the existing bounded scalar adapter.
  static final _advNumber='[+-]?$_num';
  static final _derivative=RegExp('^(?:differentiate|(?:calculate |compute |evaluate )?derivative of)\\s+(.+?)\\s+at\\s+x\\s*=\\s*($_advNumber)\$',caseSensitive:false);
  static final _integral=RegExp('^(?:integrate|(?:calculate |compute |evaluate )?integral of)\\s+(.+?)\\s+from\\s+($_advNumber)\\s+to\\s+($_advNumber)\$',caseSensitive:false);
  static final _quantityFormula=RegExp(r'^(?:calculate|compute|evaluate)\s+(.+?)\s+where\s+(.+?)\s+in\s+(\S+)$',caseSensitive:false);
  static String _advNormal(String input)=>input.trim().replaceAll(RegExp(r'[×·]'),'*').replaceAll('÷','/').replaceAll('−','-').replaceAll('²','^2').replaceAll('³','^3').replaceAll('π','pi').replaceFirst(RegExp(r'\?$'),'').trim();
  static bool advancedRequest(String input){if(verificationRequest(input))return true;final q=_advNormal(input);return RegExp(r'^(?:differentiate|integrate|(?:calculate |compute |evaluate )?(?:derivative|integral) of)\b',caseSensitive:false).hasMatch(q)||_quantityFormula.hasMatch(q);}
  static String _calculusExpression(String source){source=source.replaceAll('**','^');if(source.isEmpty||source.length>120||RegExp(r'[%]|\b(?:floor|ceil|tan)\b').hasMatch(source))_fail();const names={'x','pi','e','sin','cos','sqrt','abs','exp','log','log10','ln'};for(final m in RegExp(r'[A-Za-z][A-Za-z0-9_]*').allMatches(source)){if(m.start>0&&RegExp(r'[A-Za-z0-9_.]').hasMatch(source[m.start-1]))continue;if(!names.contains(m[0]))_fail();}for(final m in RegExp(r'\^').allMatches(source)){final tail=source.substring(m.end),p=RegExp('^\\s*($_advNumber)').firstMatch(tail);if(p==null||double.parse(p[1]!).abs()>12||RegExp(r'^[\^\.eE]').hasMatch(tail.substring(p.end).trimLeft()))_fail();}return source;}
  static double _quantityLiteral(String text){final v=_bound(double.parse(text));if(v==0&&RegExp(r'[1-9]').hasMatch(text.split(RegExp(r'[eE]')).first)||v!=0&&v.abs()<1e-100)_fail();return v;}
  static double _nonzeroProduct(double a,double b){final v=_bound(a*b);if(a!=0&&b!=0&&v==0)_fail();return v;}
  static Map<String,dynamic>? _advanced(String q,bool plus,{bool strict=false}){
    if(!advancedRequest(q))return null;
    Map<String,dynamic> bad(String status)=>{'status':status,'advanced':true};
    if(!plus)return bad('restricted');
    Map<String,dynamic> ok(String method,num value,[String? unit])=>{'status':'ok','advanced':true,'method':method,'value':_bound(value),'unit':?unit};
    try{
      if(q.length>180)_fail();final quantityMatch=_quantityFormula.firstMatch(q);
      if(quantityMatch!=null){
        final bindings=<String,(double,List<int>)>{};final rows=quantityMatch[2]!.split(',');if(rows.isEmpty||rows.length>8)_fail();
        for(final row in rows){final part=RegExp('^([A-Za-z][A-Za-z0-9_]{0,11})\\s*=\\s*($_advNumber)\\s+(\\S+)\$').firstMatch(row.trim());if(part==null||bindings.containsKey(part[1])||const {'pi','e'}.contains(part[1]))_fail();final u=_quantity(part[3]!);bindings[part[1]!]=(_nonzeroProduct(_quantityLiteral(part[2]!),u.$1),u.$2);}
        final body=quantityMatch[1]!.trim().replaceAllMapped(RegExp(r'\s*([*/^])\s*'),(m)=>m[1]!);final factor=RegExp('([A-Za-z][A-Za-z0-9_]{0,11}|$_num)(?:\\^(-?[0-9]{1,2}))?');
        int pos=0,sign=1,count=0;double product=1;final d=[0,0,0,0,0,0];final used=<String>{};
        while(pos<body.length){final t=factor.matchAsPrefix(body,pos);if(t==null||++count>12)_fail();final p=sign*int.parse(t[2]??'1'),base=t[1]!;if(p.abs()>6)_fail();double value;if(bindings.containsKey(base)){final u=bindings[base]!;used.add(base);value=u.$1;for(var i=0;i<6;i++){d[i]+=p*u.$2[i];}}else if(_signed.hasMatch(base)){value=_quantityLiteral(base);}else if(base=='pi'||base=='e'){value=base=='pi'?math.pi:math.e;}else{_fail();}if(value==0&&p<=0)_fail();final power=_bound(math.pow(value,p));if(value!=0&&power==0)_fail();product=_nonzeroProduct(product,power);pos=t.end;if(pos==body.length)break;final op=body[pos++];if((op!='*'&&op!='/')||pos==body.length)_fail();sign=op=='/'?-1:1;}
        if(count==0||used.length!=bindings.length)_fail();final target=_quantity(quantityMatch[3]!);if(!_same((1.0,d),target))return bad('incompatible');final output=_bound(product/target.$1);if(product!=0&&output==0)_fail();return ok('quantity',output,quantityMatch[3]);
      }
      double calc(String body,double x){final y=_expression(body,{'x':x},strict:strict);if(y.abs()>1e30)_fail();return y;}
      final dm=_derivative.firstMatch(q);if(dm!=null){final x=_algLiteral(dm[2]!),h=1e-4*math.max(1.0,x.abs());if(x.abs()>10000)_fail();final body=_calculusExpression(dm[1]!);final y=[x-2*h,x-h,x-h/2,x,x+h/2,x+h,x+2*h].map((t)=>calc(body,t)).toList();final a=y[0],b=y[1],c=y[2],d=y[3],e=y[4],f=y[5],g=y[6];final left=(3*d-4*b+a)/(2*h),right=(-3*d+4*f-g)/(2*h),coarse=(f-b)/(2*h),fine=(e-c)/h;if([left,right,coarse].any((v)=>(v-fine).abs()>1e-4*math.max(1.0,fine.abs())))_fail();return ok('derivative',fine);}
      final im=_integral.firstMatch(q);if(im==null)_fail();final a=_algLiteral(im[2]!),b=_algLiteral(im[3]!),delta=b-a;if(math.max(a.abs(),b.abs())>10000||delta.abs()<1e-8)_fail();final body=_calculusExpression(im[1]!),y=List<double>.generate(129,(i)=>calc(body,a+delta*i/128));final scale=y.fold<double>(1,(v,x)=>math.max(v,x.abs())),offset=.371;for(var i=0;i<128;i+=7){final z=calc(body,a+delta*(i+offset)/128);if((z-((1-offset)*y[i]+offset*y[i+1])).abs()>.005*scale)_fail();}double simpson(List<double> v)=>delta/(3*(v.length-1))*_sum(List<double>.generate(v.length,(i)=>v[i]*(i==0||i==v.length-1?1:i.isOdd?4:2)));final fine=simpson(y),coarse=simpson([for(var i=0;i<y.length;i+=2)y[i]]);if((fine-coarse).abs()>1e-4*math.max(1.0,fine.abs()))_fail();return ok('integral',fine);
    } on FormatException {return bad('unsupported');} on ArgumentError {return bad('unsupported');} on TypeError {return bad('unsupported');}
  }
  static String _advancedMessage(Map<String,dynamic> r){if(r['status']=='restricted')return 'Advanced calculation tutoring requires current Plus access. Basic calculations remain available.';if(r['status']=='incompatible')return 'The supplied quantities do not match the requested output dimensions. No result is assumed.';if(r['status']!='ok')return 'Unable to resolve this bounded calculation. Provide explicit real expression and point or finite limits, or a product of quantities with a target unit. No result is assumed.';final value=double.parse((r['value'] as num).toDouble().toStringAsPrecision(8));if(r['method']=='quantity')return 'Approximate result: $value ${r['unit']}. Converted supplied quantities to SI, evaluated the explicit product and converted to the requested unit. Dimensions match; the formula and physical assumptions are not independently established.';final method=r['method']=='derivative'?'central difference with one-sided and refinement checks':'composite Simpson sampling at 64 and 128 intervals';return 'Approximate result: $value. Used $method. Assumes a smooth real function over the sampled domain, angles in radians. Agreement of samples is not a symbolic proof or guaranteed error bound.';}
  // Reuse the existing bounded local numerical adapter for M38A.
  static bool verificationRequest(String input)=>RegExp(r'^verify\b',caseSensitive:false).hasMatch(input.trim())&&(RegExp(r'^verify root\b',caseSensitive:false).hasMatch(input.trim())||RegExp(r';\s*result\s*:',caseSensitive:false).hasMatch(input));
  static Map<String,dynamic>? _verification(String q,bool plus){
    if(!verificationRequest(q))return null;
    Map<String,dynamic> out(String status,[Map<String,dynamic> fields=const {}])=>{'verification':true,'status':status,...fields};
    if(!plus)return out('restricted');if(q.length>300)return out('unsupported');
    try{
      final root=RegExp(r'^verify root x\s*=\s*('+_advNumber+r')\s+in\s+(.+?)\s*=\s*(.+)$',caseSensitive:false).firstMatch(q);
      if(root!=null){
        final x=_quantityLiteral(root[1]!);if(x.abs()>1e12||root[2]!.length>180||root[3]!.length>180)_fail();
        (bool,double,double,double) substitute(double candidate){
          final left=_expression(root[2]!.replaceAll('**','^'),{'x':candidate},strict:true),right=_expression(root[3]!.replaceAll('**','^'),{'x':candidate},strict:true),residual=_bound(left-right);
          double scale=math.max(left.abs(),right.abs());
          try{final terms=<double>[];for(final side in [root[2]!,root[3]!]){final c=_polynomial(side);for(var i=0;i<c.length;i++){terms.add((c[i]*math.pow(candidate,i)).abs().toDouble());}}scale=math.max(scale,_sum(terms));}on FormatException{}on ArgumentError{}
          return (residual==0||residual.abs()<=1e-8*scale,left,right,residual);
        }
        final (match,left,right,residual)=substitute(x);final candidates=<double>[];
        if(!match){final solved=_algebra('solve ${root[2]}=${root[3]}');if(solved?['kind']=='roots'){for(final n in (solved!['values'] as List).take(2)){final v=(n as num).toDouble();try{if(v.abs()<=1e12&&substitute(v).$1)candidates.add(v);}on FormatException{}on ArgumentError{}}}}
        return out(match?'match':'mismatch',{'method':'root','left':left,'right':right,'residual':residual,'root':x,'candidates':candidates});
      }
      final m=RegExp(r'^verify\s+(.+?)\s*;\s*result\s*:\s*('+_advNumber+r')(?:\s+(\S+))?$',caseSensitive:false).firstMatch(q);
      if(m==null||RegExp(r'^verify\b',caseSensitive:false).hasMatch(m[1]!.trim())||m[1]!.length>180)_fail();
      final r=answer(m[1]!,plus:true,strict:true);var claim=_quantityLiteral(m[2]!);final unit=m[3];
      if(r==null)_fail();if(r['status']=='incompatible')return out('incompatible');if(r['status']!='ok'||r['value'] is! num)_fail();
      final value=(r['value'] as num).toDouble(),expected=r['unit'] as String?;final fields=<String,dynamic>{'value':value,'unit':expected};
      if((unit!=null)!=(expected!=null))return out('incompatible',fields);
      if(unit!=null){final a=_quantity(unit),b=_quantity(expected!);if(!_same(a,b))return out('incompatible',fields);claim=_nonzeroProduct(claim,a.$1/b.$1);}
      return out(value==claim||(value-claim).abs()<=1e-6*math.max(value.abs(),claim.abs())?'match':'mismatch',{...fields,'method':'value'});
    }on FormatException{return out('unsupported');}on ArgumentError{return out('unsupported');}
  }
  static String _verificationMessage(Map<String,dynamic> r){
    if(r['status']=='restricted')return 'Advanced calculation tutoring requires current Plus access. Basic calculations remain available.';
    if(r['status']=='unsupported')return 'Unable to verify this claim in the bounded real numerical domain. Check the original equation, explicit operands and units. No result is assumed.';
    String fmt(dynamic v)=>double.parse((v as num).toDouble().toStringAsPrecision(10)).toString();
    String value()=>fmt(r['value'])+(r['unit']!=null?' ${r['unit']}':'');
    if(r['status']=='incompatible')return 'Unit or dimensional mismatch; the supplied claim is not established.${r['value'] is num?' Independently calculated value: ${value()}.':''} Formula applicability and assumptions are not independently established.';
    if(r['method']=='root')return '${r['status']=='match'?'Candidate agrees with':'Candidate contradicts'} the original equation on numerical substitution: left = ${fmt(r['left'])}, right = ${fmt(r['right'])}, residual = ${fmt(r['residual'])}.${(r['candidates'] as List).isNotEmpty?' Rechecked polynomial candidates: x = ${(r['candidates'] as List).map(fmt).join(', ')}.':''} This is a bounded approximate substitution check, not proof of all roots or physical admissibility.';
    return '${r['status']=='match'?'Claim agrees with':'Claim disagrees with'} the independent approximate calculation: ${value()}. Only the explicit computation and supported dimensions were checked; formula applicability and assumptions are not independently established.';
  }
  static Map<String,dynamic>? answer(String input,{bool plus=false,bool strict=false}){
    var q=input.trim().replaceAll(RegExp(r'[×·]'),'*').replaceAll('÷','/').replaceAll('−','-').replaceAll('²','^2').replaceAll('³','^3').replaceAll('π','pi').replaceFirst(RegExp(r'\?$'),'').trim();
    final check=_verification(q,plus);if(check!=null)return check;
    final adv=_advanced(q,plus,strict:strict);if(adv!=null)return adv;
    final extended=_algebra(q);if(extended!=null)return extended;
    final convert=RegExp(r'^convert\s+(.+?)\s+([^\s]+)\s+to\s+([^\s]+)$',caseSensitive:false).firstMatch(q),dimension=RegExp(r'^check dimensions\s+([^\s]+)\s*=\s*([^\s]+)$',caseSensitive:false).firstMatch(q);
    final prefix=RegExp(r'^(?:calculate|compute|evaluate|what is)\s+',caseSensitive:false);var body=q.replaceFirst(prefix,'');final explicit=prefix.hasMatch(q)&&(RegExp(r'^[0-9.(+\-]').hasMatch(body)||RegExp(r'\s+where\s+',caseSensitive:false).hasMatch(body)||RegExp(r'^(?:pi|e)\b').hasMatch(body));
    if(convert==null&&dimension==null&&!explicit&&!RegExp(r'^[0-9.eE+*/%^()\-\s]+$').hasMatch(body)&&!RegExp(r'^(?:sqrt|abs|sin|cos|tan|ln|log|log10|exp|floor|ceil)\(').hasMatch(body))return null;
    if(q.length>180)return {'status':'unsupported'};
    try{
      if(convert!=null){if(!_signed.hasMatch(convert[1]!))_fail();final a=_quantity(convert[2]!),b=_quantity(convert[3]!);if(!_same(a,b))return {'status':'incompatible'};return {'status':'ok','value':strict?_nonzeroProduct(_quantityLiteral(convert[1]!),a.$1/b.$1):_bound(_bound(double.parse(convert[1]!))*(a.$1/b.$1)),'unit':convert[3]};}
      if(dimension!=null)return {'status':_same(_quantity(dimension[1]!),_quantity(dimension[2]!))?'compatible':'incompatible'};
      final split=body.split(RegExp(r'\s+where\s+',caseSensitive:false));if(split.length>2)_fail();final bindings=<String,double>{};if(split.length==2){final rows=split[1].split(',');if(rows.length>8)_fail();for(final row in rows){final pair=row.trim().split('=');if(pair.length!=2)_fail();final k=pair[0].trim(),v=pair[1].trim();if(!RegExp(r'^[a-zA-Z][a-zA-Z0-9_]{0,11}$').hasMatch(k)||k=='pi'||k=='e'||bindings.containsKey(k)||!_signed.hasMatch(v))_fail();bindings[k]=strict?_quantityLiteral(v):_bound(double.parse(v));}}
      body=split[0].replaceAll('**','^').replaceAllMapped(RegExp('($_num)\\s*%\\s+of\\s+',caseSensitive:false),(m)=>'(${m[1]}/100)*');return {'status':'ok','value':_expression(body,bindings,strict:strict)};
    } on FormatException {return {'status':'unsupported'};} on ArgumentError {return {'status':'unsupported'};}
  }
  static String message(Map<String,dynamic>? r){if(r!=null&&r['verification']==true)return _verificationMessage(r);if(r!=null&&r['advanced']==true)return _advancedMessage(r);if(r!=null&&(r.containsKey('kind')||r['status']=='all_real'||r['status']=='no_real'))return _algebraMessage(r);if(r==null||r['status']=='unsupported')return 'Unable to resolve locally. Use explicit arithmetic, units, polynomial, statistics or matrix syntax within the supported limits. No result is assumed.';if(r['status']=='compatible')return 'Dimensions are compatible; this does not establish equation validity.';if(r['status']=='incompatible')return 'Dimensions are incompatible; no conversion or equivalence is valid.';final v=(r['value'] as num).toDouble();return 'Approximate result: ${double.parse(v.toStringAsPrecision(10))}${r['unit']!=null?' ${r['unit']}':''}. Not a symbolic derivation or verified design.';}
  // M52B: pure explicit-premise composition, using the same bounded grammar as Python/JS.
  static Map<String,dynamic> composePremises(Object? facts,Object? rules,Object? query,{Object? assumptions=const <String>[]}) {
    final literal=RegExp(r'^!?[a-z][a-z0-9_]{0,47}$');
    bool valid(Object? x)=>x is String&&literal.hasMatch(x)&&!x.contains(RegExp(r'[\r\n]'));
    String opp(String x)=>x.startsWith('!')?x.substring(1):'!$x';
    String atom(String x)=>x.startsWith('!')?x.substring(1):x;
    Map<String,dynamic> bad()=>{'status':'unsupported','reason':'invalid_or_out_of_bounds'};
    if(query is! String||!valid(query)||facts is! List||facts.length>64||rules is! List||rules.length>64||assumptions is! List||assumptions.length>16)return bad();
    if(!facts.every(valid)||!assumptions.every(valid))return bad();
    final f=facts.cast<String>(),a=assumptions.cast<String>();
    if(a.toSet().length!=a.length||a.any((x)=>a.contains(opp(x))))return bad();
    final ids=<String>{},atoms=<String>{...f.map(atom),...a.map(atom),atom(query)},ordered=<Map<String,dynamic>>[];
    for(final r in rules){
      if(r is! Map||r.length!=3||!r.containsKey('id')||!r.containsKey('if')||!r.containsKey('then'))return bad();
      final id=r['id'],parents=r['if'],then=r['then'];
      if(id is! String||!valid(id)||id.startsWith('!')||!ids.add(id)||parents is! List||parents.isEmpty||parents.length>8||!parents.every(valid)||parents.toSet().length!=parents.length||then is! String||!valid(then))return bad();
      final p=parents.cast<String>();atoms.addAll(p.map(atom));atoms.add(atom(then));ordered.add({'id':id,'if':p,'then':then});
    }
    if(atoms.length>128)return bad();
    final replaced=a.map(atom).toSet(),known=<String,Map<String,dynamic>>{};
    for(final x in (f.toSet().toList()..sort())){if(!replaced.contains(atom(x)))known[x]={'literal':x,'kind':'premise','parents':<String>[]};}
    for(final x in (a.toList()..sort())){known[x]={'literal':x,'kind':'assumption','parents':<String>[]};}
    ordered.sort((a,b)=>(a['id'] as String).compareTo(b['id'] as String));
    for(var i=0;i<257;i++){bool changed=false;for(final r in ordered){final t=r['then'] as String,p=r['if'] as List<String>;if(!known.containsKey(t)&&p.every(known.containsKey)){known[t]={'literal':t,'kind':'implication','rule':r['id'],'parents':p.toList()..sort()};changed=true;}}if(!changed)break;}
    final conflicts=known.keys.where((x)=>!x.startsWith('!')&&known.containsKey(opp(x))).toList()..sort();
    final positive=known.containsKey(query),negative=known.containsKey(opp(query)),verdict=positive?(negative?'both':'supported'):(negative?'opposed':'unknown');
    final trace=<Map<String,dynamic>>[],seen=<String>{};
    void witness(String x){if(!known.containsKey(x)||!seen.add(x))return;final r=known[x]!;for(final p in r['parents'] as List<String>){witness(p);}trace.add(r);}
    witness(query);witness(opp(query));
    final missing=<String>{};for(final r in ordered){if(r['then']==query||r['then']==opp(query)){missing.addAll((r['if'] as List<String>).where((p)=>!known.containsKey(p)));}}
    return {'status':conflicts.isNotEmpty?'conflict':verdict,'query_support':verdict,'query':query,'trace':trace,'conflicts':conflicts,'missing_direct_premises':missing.toList()..sort(),'assumptions':a.toList()..sort(),'interpretation':'conditional_on_supplied_premises_and_rules'};
  }
  static Map<String,dynamic> comparePremiseScenarios(Object? facts,Object? rules,Object? query,Object? assumptions){
    final baseline=composePremises(facts,rules,query),hypothetical=composePremises(facts,rules,query,assumptions:assumptions);
    if(baseline['status']=='unsupported'||hypothetical['status']=='unsupported')return {'status':'unsupported','reason':'invalid_or_out_of_bounds'};
    return {'status':'comparison','baseline':baseline,'hypothetical':hypothetical,'changed':baseline['status']!=hypothetical['status'],'interpretation':'rule_based_hypothesis_not_causal_proof'};
  }
  static Map<String,dynamic>? parsePremiseQuestion(String text){
    if(text.length>2400||text.codeUnits.any((c)=>c<32||c>126))return null;
    final clauses=text.trim().split(';').map((x)=>x.trim()).toList();
    if(clauses.length<2||clauses.length>82||!clauses[0].toLowerCase().startsWith('given '))return null;
    String? lit(String s){s=s.trim().toLowerCase();if(s.startsWith('not '))s='!${s.substring(4)}';s=s.replaceAll(' ','_');return RegExp(r'^!?[a-z][a-z0-9_]{0,47}$').hasMatch(s)?s:null;}
    List<String?> group(String s)=>s.split(RegExp(r'\s+and\s+|,\s*',caseSensitive:false)).map(lit).toList();
    final facts=group(clauses[0].substring(6)),rules=<Map<String,dynamic>>[];List<String?> assumptions=[];String? query;String mode='deduce';bool have=false;
    for(final clause in clauses.skip(1)){
      if(query!=null)return null;
      var m=RegExp(r'^if (.+?) then (.+)$',caseSensitive:false).firstMatch(clause);
      if(m!=null&&!have){rules.add({'id':'r${(rules.length+1).toString().padLeft(2,'0')}','if':group(m[1]!),'then':lit(m[2]!)});continue;}
      m=RegExp(r'^assume (.+)$',caseSensitive:false).firstMatch(clause);
      if(m!=null&&!have){assumptions=group(m[1]!);have=true;continue;}
      m=RegExp(r'^(does|compare) (.+?) follow\?$',caseSensitive:false).firstMatch(clause);if(m==null)return null;query=lit(m[2]!);mode=m[1]!.toLowerCase()=='compare'?'compare':'deduce';if(query==null)return null;
    }
    if(query==null||(mode=='compare'&&!have)||composePremises(facts,rules,query,assumptions:assumptions)['status']=='unsupported')return null;
    return {'facts':facts,'rules':rules,'query':query,'assumptions':assumptions,'mode':mode};
  }
  static Map<String,dynamic> explainPremiseQuestion(String text){
    final p=parsePremiseQuestion(text);if(p==null)return {'status':'unsupported','message':'Use explicit given, if/then and does ... follow? clauses. No premises were inferred.'};
    String show(dynamic v){final x=v as String;return (x.startsWith('!')?'not ':'')+(x.startsWith('!')?x.substring(1):x).replaceAll('_',' ');}
    final query=p['query'];
    String explain(Map<String,dynamic> r){
      if(r['status']=='conflict')return 'The supplied premises or implications conflict: ${(r['conflicts'] as List).map(show).join(', ')}. No clean conclusion follows.';
      var out=<String,String>{'supported':'Under the supplied premises and rules, the proposition “${show(query)}” follows.','opposed':'Under the supplied premises and rules, the opposite of “${show(query)}” follows.','unknown':'The supplied premises and rules do not establish whether “${show(query)}” follows.'}[r['status']]!;
      for(final s in r['trace'] as List){if(s['kind']=='implication')out+=' From ${(s['parents'] as List).map(show).join(', ')}, rule ${s['rule']} gives ${show(s['literal'])}.';}
      if((r['assumptions'] as List).isNotEmpty)out+=' Hypothetical assumptions: ${(r['assumptions'] as List).map(show).join(', ')}.';
      if(r['status']=='unknown'&&(r['missing_direct_premises'] as List).isNotEmpty)out+=' Missing direct premises: ${(r['missing_direct_premises'] as List).map(show).join(', ')}.';
      return '$out This is not independent factual or causal verification.';
    }
    if(p['mode']=='compare'){final r=comparePremiseScenarios(p['facts'],p['rules'],query,p['assumptions']);return {...r,'message':'Baseline: ${explain(r['baseline'] as Map<String,dynamic>)} Hypothetical: ${explain(r['hypothetical'] as Map<String,dynamic>)}'};}
    final r=composePremises(p['facts'],p['rules'],query,assumptions:p['assumptions']);return {...r,'message':explain(r)};
  }
  /// Exact categorical deduction over controlled class labels, not factual claims.
  static Map<String,dynamic>? categoricalQuestion(String input){
    final q=input.trim(),explicit=RegExp(r'^syllogism\s*:',caseSensitive:false).hasMatch(q),natural=RegExp(r'^(?:all|no|some) [a-z]',caseSensitive:false).hasMatch(q)&&RegExp(r'\btherefore\b',caseSensitive:false).hasMatch(q);
    if(!explicit&&!natural)return null;
    Map<String,dynamic> bad()=>{'status':'unsupported','message':'Use complete categorical statements, for example: All mammals are animals; All whales are mammals; Therefore all whales are animals. Use all, no, some or some ... are not. No conclusion inferred.'};
    if(q.length>300||q.codeUnits.any((x)=>x<32||x>126))return bad();
    final parts=q.replaceFirst(RegExp(r'^syllogism\s*:\s*',caseSensitive:false),'').replaceFirst(RegExp(r'[.?]$'),'').split(RegExp(r'\s*[;.]\s*')).map((x)=>x.trim().toLowerCase()).toList();
    if(parts.length<2||parts.length>9||!parts.last.startsWith('therefore '))return bad();
    final names=<String>{};
    Map<String,String> parse(String text){
      final m=RegExp(r'^(all|no|some) ([a-z][a-z0-9]*(?: [a-z][a-z0-9]*){0,3}) are (not )?([a-z][a-z0-9]*(?: [a-z][a-z0-9]*){0,3})$').firstMatch(text);
      if(m==null||m[2]!.length>48||m[4]!.length>48||m[3]!=null&&m[1]!='some'||RegExp(r'\b(?:and|or|not|are|is|if|unless|except|only|all|some|no|therefore)\b').hasMatch('${m[2]!} ${m[4]!}'))throw const FormatException('Unsupported class');
      names.addAll([m[2]!,m[4]!]);if(names.length>8)throw const FormatException('Class limit');return {'kind':m[1]=='some'&&m[3]!=null?'someNot':m[1]!,'a':m[2]!,'b':m[4]!};
    }
    try{
      final goal=parse(parts.removeLast().substring(10)),premises=parts.map(parse).toList(),classes=names.toList()..sort();
      bool member(int bits,String n)=>(bits&(1<<classes.indexOf(n)))!=0;
      bool pair(int bits,Map<String,String> r)=>member(bits,r['a']!)&&({'all','someNot'}.contains(r['kind'])?!member(bits,r['b']!):member(bits,r['b']!));
      List<List<String>>? model(List<Map<String,String>> rules){final universal=rules.where((r)=>{'all','no'}.contains(r['kind'])),exist=rules.where((r)=>{'some','someNot'}.contains(r['kind'])),allowed=<int>[];for(var i=0;i<(1<<classes.length);i++){if(!universal.any((r)=>pair(i,r)))allowed.add(i);}final chosen=<int>[];for(final r in exist){final candidates=allowed.where((i)=>pair(i,r));if(candidates.isEmpty)return null;final hit=candidates.first;if(!chosen.contains(hit))chosen.add(hit);}if(chosen.isEmpty)chosen.add(allowed.first);return chosen.map((i)=>classes.where((n)=>member(i,n)).toList()).toList();}
      const opposite={'all':'someNot','no':'some','some':'no','someNot':'all'};
      if(model(premises)==null)return {'status':'conflict','message':'No categorical model satisfies the premises. No conclusion is certified.'};
      final witness=model([...premises,goal]),counterexample=model([...premises,{...goal,'kind':opposite[goal['kind']]!}]);
      final status=counterexample==null?'entailed':witness==null?'opposed':'underdetermined';
      String display(List<List<String>> m)=>List.generate(m.length,(i)=>'individual ${i+1}: ${m[i].isEmpty?'none of the named classes':m[i].join(', ')}').join('; ');
      final message='${{'entailed':'The conclusion follows from the supplied categorical premises.','opposed':'The conclusion is contradicted by the supplied categorical premises.','underdetermined':'The conclusion is not entailed; the premises permit both cases.'}[status]!}${counterexample!=null?' Countermodel: ${display(counterexample)}.':''}${status=='underdetermined'?' Supporting model: ${display(witness!)}.':''} Universal statements alone do not establish existence. Class names are treated as exact labels; factual truth is not verified.';
      return {'status':status,'witness':witness,'counterexample':counterexample,'message':message};
    }catch(_){return bad();}
  }
  /// Parse exact natural-language clauses into the existing truth-model solver.
  /// No guessed semantic, causal, pronoun or synonym equivalence.
  static Map<String,dynamic>? naturalDeduction(String input,{int? scenarioIndex,bool negate=false}) {
    final q=input.trim();
    if(!(RegExp(r'\btherefore\b',caseSensitive:false).hasMatch(q)||RegExp(r'(?:^|[;.])\s*(?:therefore |does it follow that |can we conclude that |is it necessarily true that )',caseSensitive:false).hasMatch(q))||!RegExp(r"(?:^|[;.])\s*(?:given that )?(?:if |either |both |neither )|\b(?:if|provided that|as long as|it is not the case that|it is false that|it is not true that|it isn't the case that)\b",caseSensitive:false).hasMatch(q))return null;
    Map<String,dynamic> bad()=>{'status':'unsupported','message':'State each premise as a complete clause, using “If …, then …”, “Either … or …”, “Both … and …”, “Neither … nor …”, “only if”, or “if and only if”, followed by “Therefore …”. Use the same wording for repeated propositions. No conclusion was inferred.'};
    if(q.length>300||q.codeUnits.any((x)=>x<32||x>126))return bad();
    final parts=q.replaceFirst(RegExp(r'[.?]$'),'').split(RegExp(r'\s*[;.]\s*'));
    if(parts.length<2||parts.length>9)return bad();
    final end=RegExp(r'^(?:therefore |does it follow that |can we conclude that |is it necessarily true that )(.+)$',caseSensitive:false).firstMatch(parts.removeLast());if(end==null)return bad();parts[0]=parts[0].replaceFirst(RegExp(r'^given that ',caseSensitive:false),'');
    final labels=<String>[],negation=RegExp(r"^(?:it is not the case that|it is false that|it is not true that|it isn't the case that) ",caseSensitive:false);
    String literal(String raw){var t=raw.trim().toLowerCase().replaceAll(RegExp(r' +'),' ');final neg=negation.hasMatch(t);if(neg)t=t.replaceFirst(negation,'');if(!RegExp(r'^[a-z][a-z0-9 ]{1,79}$').hasMatch(t)||RegExp(r'\b(?:if|then|either|or|and|not|no|never|unless|except|only|both|neither|nor|all|some|every|therefore|may|might|must|probably|provided that|as long as|it is false that)\b').hasMatch(t))throw const FormatException('ambiguous clause');var i=labels.indexOf(t);if(i<0){i=labels.length;if(i>=8)throw const FormatException('bound');labels.add(t);}return '${neg?'!':''}p$i';}
    // Explicit grouping only; preserve the same bounded truth-model semantics as PWA.
    String group(String t,[int depth=0]){if(negation.hasMatch(t)){if(depth>=2)throw const FormatException('negation depth');return '!(${group(t.replaceFirst(negation,''),depth+1)})';}var m=RegExp(r'^both (.+?) and (.+)$',caseSensitive:false).firstMatch(t);if(m!=null)return '(${literal(m[1]!)} & ${literal(m[2]!)})';m=RegExp(r'^neither (.+?) nor (.+)$',caseSensitive:false).firstMatch(t);if(m!=null)return '(!(${literal(m[1]!)}) & !(${literal(m[2]!)}))';m=RegExp(r'^either (.+?) or (.+?)( but not both)?$',caseSensitive:false).firstMatch(t);if(m!=null){final a=literal(m[1]!),b=literal(m[2]!);return m[3]!=null?'(($a | $b) & !($a & $b))':'($a | $b)';}return literal(t);}
    String expression(String t){if(negation.hasMatch(t)&&RegExp(r'\b(?:if|provided that|as long as)\b',caseSensitive:false).hasMatch(t))throw const FormatException('ambiguous negated conditional');var m=RegExp(r'^if (.+?),? then (.+)$',caseSensitive:false).firstMatch(t);if(m!=null)return '(${group(m[1]!.replaceFirst(RegExp(r',$'),''))} -> ${group(m[2]!)})';m=RegExp(r'^(.+?) if and only if (.+)$',caseSensitive:false).firstMatch(t);if(m!=null){final a=group(m[1]!),b=group(m[2]!);return '(($a -> $b) & ($b -> $a))';}m=RegExp(r'^(.+?) only if (.+)$',caseSensitive:false).firstMatch(t);if(m!=null)return '(${group(m[1]!)} -> ${group(m[2]!)})';m=RegExp(r'^(.+?) (?:if|provided that|as long as) (.+)$',caseSensitive:false).firstMatch(t);if(m!=null)return '(${group(m[2]!)} -> ${group(m[1]!)})';return group(t);}
    try{final goal=expression(end[1]!),premises=parts.map(expression).toList(),r=_evaluatePropositions([...premises,'therefore $goal'],bad,scenarioIndex:scenarioIndex,negate:negate);if(r['status']=='unsupported')return r;final message=(r['message'] as String).replaceAllMapped(RegExp(r'\bp([0-7])\b'),(m)=>'“${labels[int.parse(m[1]!)]}”');return {...r,'labels':labels,'message':'$message Either/or is inclusive unless explicitly stated “but not both”; only if introduces a necessary condition, while a trailing if/provided that/as long as introduces a sufficient condition; the exact clauses are evaluated as supplied.'};}catch(_){return bad();}
  }
  static Map<String,dynamic>? argumentScenario(String source,String follow){
    if(source.length>300)return null;final f=follow.trim();if(RegExp(r'^(?:why|why does that follow|explain the reasoning|which premises are necessary|which premises are needed)\??$',caseSensitive:false).hasMatch(f)){final base=propositionalQuestion(source)??naturalDeduction(source);return base!=null&&base['status']!='unsupported'?base:null;}final m=RegExp(r'^what if premise (\d{1,2}) (?:is |were )(removed|false)\?$',caseSensitive:false).firstMatch(f);if(m==null)return null;
    final index=int.parse(m[1]!),negate=m[2]!.toLowerCase()=='false';
    if(RegExp(r'^logic\s*:',caseSensitive:false).hasMatch(source.trim())){final base=propositionalQuestion(source);if(base==null||base['status']=='unsupported')return null;final parts=source.trim().replaceFirst(RegExp(r'^logic\s*:\s*',caseSensitive:false),'').split(';').map((x)=>x.trim().toLowerCase()).toList();return _evaluatePropositions(parts,()=>{'status':'unsupported','message':'The preceding argument cannot be evaluated.'},scenarioIndex:index,negate:negate);}
    final base=naturalDeduction(source);return base!=null&&base['status']!='unsupported'?naturalDeduction(source,scenarioIndex:index,negate:negate):null;
  }
  /// Bounded exhaustive propositional entailment over explicit student-supplied symbols.
  static Map<String,dynamic>? propositionalQuestion(String input) {
    if(!RegExp(r'^logic\s*:',caseSensitive:false).hasMatch(input.trim()))return null;
    Map<String,dynamic> bad()=>{'status':'unsupported','message':'Use logic: (a | b); !a; therefore b. Use explicit propositions, ! (not), & (and), | (or), -> (implies), and parentheses. No conclusion inferred.'};
    if(input.length>300||input.codeUnits.any((x)=>x<32||x>126))return bad();
    final parts=input.trim().replaceFirst(RegExp(r'^logic\s*:\s*',caseSensitive:false),'').split(';').map((s)=>s.trim().toLowerCase()).toList();
    if(parts.length<2||parts.length>9||!parts.last.startsWith('therefore '))return bad();
    return _evaluatePropositions(parts,bad);
  }
  static Map<String,dynamic> _evaluatePropositions(List<String> parts,Map<String,dynamic> Function() bad,{int? scenarioIndex,bool negate=false}) {
    final atoms=<String>{};const prec={'!':4,'&':3,'|':2,'->':1};
    List<String> parse(String s){
      final tokens=RegExp(r'[a-z][a-z0-9_]{0,15}|->|[!&|()]').allMatches(s).map((m)=>m[0]!).toList();
      if(tokens.isEmpty||tokens.length>80||tokens.join()!=s.replaceAll(' ',''))throw const FormatException('syntax');
      final output=<String>[],ops=<String>[];bool operand=true;int depth=0;
      for(final t in tokens){
        if(RegExp(r'^[a-z]').hasMatch(t)){if(!operand)throw const FormatException('operand');atoms.add(t);if(atoms.length>8)throw const FormatException('bound');output.add(t);operand=false;}
        else if(t=='('){if(!operand||++depth>16)throw const FormatException('depth');ops.add(t);}
        else if(t==')'){if(operand||depth--<=0)throw const FormatException('parenthesis');while(ops.isNotEmpty&&ops.last!='('){output.add(ops.removeLast());}if(ops.isEmpty||ops.removeLast()!='(')throw const FormatException('parenthesis');}
        else if(t=='!'){if(!operand)throw const FormatException('negation');ops.add(t);}
        else {if(operand)throw const FormatException('operator');while(ops.isNotEmpty&&ops.last!='('&&(prec[ops.last]!>prec[t]!||prec[ops.last]==prec[t]&&t!='->')){output.add(ops.removeLast());}ops.add(t);operand=true;}
      }
      if(operand||depth!=0)throw const FormatException('incomplete');while(ops.isNotEmpty){output.add(ops.removeLast());}return output;
    }
    try{
      final goal=parse(parts.last.substring(10)),premises=parts.take(parts.length-1).map(parse).toList(),names=atoms.toList()..sort();
      bool value(List<String> post,Map<String,bool> env){final st=<bool>[];for(final t in post){if(t=='!'){st.add(!st.removeLast());}else if(prec.containsKey(t)){final b=st.removeLast(),a=st.removeLast();st.add(t=='&'?a&&b:t=='|'?a||b:!a||b);}else{st.add(env[t]!);}}if(st.length!=1)throw const FormatException('expression');return st.single;}
      final count=1<<names.length,all=(1<<premises.length)-1;
      final models=<({int mask,bool goal,Map<String,bool> env})>[];
      for(int bits=0;bits<count;bits++){
        final env=<String,bool>{for(int i=0;i<names.length;i++)names[i]:(bits&(1<<i))!=0};
        int mask=0;for(int i=0;i<premises.length;i++){if(value(premises[i],env))mask|=1<<i;}
        models.add((mask:mask,goal:value(goal,env),env:env));
      }
      ({String status,int satisfying,int support,Map<String,bool>? counterexample,Map<String,bool>? witness}) classify(int required,[int forbidden=0]){
        int satisfying=0,support=0;Map<String,bool>? counterexample,witness;
        for(final m in models){if((m.mask&required)!=required||(m.mask&forbidden)!=0)continue;satisfying++;if(m.goal){support++;witness??=m.env;}else{counterexample??=m.env;}}
        return (status:satisfying==0?'conflict':support==satisfying?'entailed':support==0?'opposed':'underdetermined',satisfying:satisfying,support:support,counterexample:counterexample,witness:witness);
      }
      final baseline=classify(all),status=baseline.status,satisfying=baseline.satisfying,support=baseline.support,counterexample=baseline.counterexample,witness=baseline.witness;
      int core=all;final essential=<int>[];
      if(status!='underdetermined'){for(int i=0;i<premises.length;i++){final bit=1<<i;if(classify(all&~bit).status!=status)essential.add(i+1);if(classify(core&~bit).status==status)core&=~bit;}}
      final minimal=status=='underdetermined'?null:<int>[for(int i=0;i<premises.length;i++)if((core&(1<<i))!=0)i+1];
      String display(Map<String,bool> o)=>names.map((n)=>'$n=${o[n]}').join(', ');
      String label(List<int> xs)=>xs.isEmpty?'none':xs.join(', ');
      var message='${{'conflict':'No assignment satisfies all premises. No conclusion is certified from inconsistent premises.','entailed':'The conclusion follows in every assignment satisfying the premises.','opposed':'The conclusion is false in every assignment satisfying the premises.','underdetermined':'The conclusion does not logically follow: both true and false cases satisfy the premises.'}[status]!} Checked $count assignments; $satisfying satisfy the premises; $support also satisfy the conclusion.${counterexample!=null?' Counterexample: ${display(counterexample)}.':''}${status=='underdetermined'?' Supporting case: ${display(witness!)}.':''}';
      if(minimal!=null)message+=' One inclusion-minimal ${status=='conflict'?'conflicting':'sufficient'} premise set: ${label(minimal)}. Individually indispensable premises for this verdict: ${label(essential)}.';
      message+=' This checks supplied propositions, not real-world facts.';
      if(scenarioIndex!=null){final i=scenarioIndex-1;if(i<0||i>=premises.length)return {'status':'unsupported','message':'Choose a premise number from the preceding argument. The conclusion is not a premise.'};final bit=1<<i,changed=classify(all&~bit,negate?bit:0);const verdict={'conflict':'inconsistent','entailed':'conclusion follows','opposed':'opposite follows','underdetermined':'conclusion is undetermined'};return {'status':'comparison','baseline_status':status,'hypothetical_status':changed.status,'changed_premise':i+1,'negated':negate,'hypothetical_satisfying':changed.satisfying,'message':'Original: ${verdict[status]}. If premise ${i+1} ${negate?'is assumed false':'is removed'}: ${verdict[changed.status]} (${changed.satisfying} consistent assignments). ${changed.counterexample!=null?'Counterexample: ${display(changed.counterexample!)}. ':''}Only this premise changes; the other premises and conclusion stay fixed. This is a logical hypothetical, not a causal prediction.'};}
      return {'status':status,'assignments':count,'satisfying':satisfying,'support':support,'counterexample':counterexample,'witness':witness,'minimal_premises':minimal,'essential_premises':essential,'message':message};
    }catch(_){return bad();}
  }
  // R307: bounded data comparisons use explicit inputs only.
  static Map<String,dynamic> compareExplicitSamples(Object? left,Object? right){
    bool valid(Object? x)=>x is List&&x.isNotEmpty&&x.length<=12&&x.every((v)=>v is int&&v.abs()<=1000000);
    if(!valid(left)||!valid(right))return {'status':'unsupported'};
    final a=(left as List).cast<int>(),b=(right as List).cast<int>();
    int sum(List<int> xs)=>xs.fold<int>(0,(s,x)=>s+x);
    final sa=sum(a),sb=sum(b),n=a.length,m=b.length,d=sa*m-sb*n;
    if(sa!=sum([...a]..sort())||sb!=sum([...b]..sort()))return {'status':'unsupported'};
    return {'status':'comparison','left_sum':sa,'right_sum':sb,'left_n':n,'right_n':m,'difference_numerator':d,'difference_denominator':n*m,'higher':d>0?'first':d<0?'second':'equal','interpretation':'descriptive_sample_only_not_population_inference'};
  }
  static Map<String,dynamic> compareExplicitAnalogy(Object? left,Object? right,Object? mapping){
    bool atom(Object? x)=>x is String&&RegExp(r'^[a-z][a-z0-9_]{0,23}$').hasMatch(x)&&!RegExp(r'[\r\n]').hasMatch(x);
    bool pairs(Object? xs,bool edges)=>xs is List&&xs.isNotEmpty&&xs.length<=12&&xs.every((x)=>x is List&&x.length==2&&x.every(atom)&&(!edges||x[0]!=x[1]))&&xs.map((x)=>(x as List).join('>')).toSet().length==xs.length;
    if(!pairs(left,true)||!pairs(right,true)||!pairs(mapping,false))return {'status':'unsupported'};
    final l=(left as List).cast<List>(),r=(right as List).cast<List>(),mp=(mapping as List).cast<List>();
    final table=<String,String>{for(final x in mp)x[0] as String:x[1] as String};
    final targets=table.values.toSet();
    bool same(Set<String> a,Set<String> b)=>a.length==b.length&&a.containsAll(b);
    if(table.length!=mp.length||targets.length!=mp.length||!same(table.keys.toSet(),l.expand((x)=>x.cast<String>()).toSet())||!same(targets,r.expand((x)=>x.cast<String>()).toSet()))return {'status':'unsupported'};
    final projected=l.map((x)=>'${table[x[0]]}>${table[x[1]]}').toSet(),actual=r.map((x)=>x.join('>')).toSet();
    List<List<String>> sorted(Set<String> xs)=>(xs.toList()..sort()).map((x)=>x.split('>')).toList();
    return {'status':'comparison','matched':sorted(projected.intersection(actual)),'unmatched':sorted(projected.difference(actual)),'extra':sorted(actual.difference(projected)),'interpretation':'supplied_relation_alignment_only_no_property_transfer'};
  }
  static Map<String,dynamic> compareExplicitOptions(Object? options,Object? weights,Object? minimums){
    if(options is! Map||options.length<2||options.length>6||weights is! List||weights.isEmpty||weights.length>6||weights.any((x)=>x is! int||x<0||x>100)||!weights.any((x)=>x!=0)||minimums is! List||minimums.length!=weights.length||minimums.any((x)=>x is! int||x.abs()>1000))return {'status':'unsupported'};
    final w=weights.cast<int>(),floors=minimums.cast<int>(),rows=<Map<String,dynamic>>[];
    for(final e in options.entries){final id=e.key,s=e.value;if(id is! String||!RegExp(r'^[a-z][a-z0-9_]{0,15}$').hasMatch(id)||RegExp(r'[\r\n]').hasMatch(id)||s is! List||s.length!=w.length||s.any((x)=>x is! int||x.abs()>1000))return {'status':'unsupported'};
      final scores=s.cast<int>(),failed=<int>[for(var i=0;i<w.length;i++)if(scores[i]<floors[i])i+1];var score=0;for(var i=0;i<w.length;i++){score+=scores[i]*w[i];}rows.add({'id':id,'eligible':failed.isEmpty,'failed_criteria':failed,'score':score});}
    rows.sort((a,b)=>(a['id'] as String).compareTo(b['id'] as String));final eligible=rows.where((r)=>r['eligible']==true).toList();int? best;for(final r in eligible){final score=r['score'] as int;if(best==null||score>best)best=score;}
    return {'status':'comparison','options':rows,'best':eligible.where((r)=>r['score']==best).map((r)=>r['id']).toList(),'interpretation':'supplied_benefits_weights_and_constraints_only'};
  }
  static Map<String,dynamic> compareEvidenceHypotheses(Object? observations,Object? hypotheses){
    final bad={'status':'unsupported','reason':'invalid_or_out_of_bounds'};bool literal(Object? x)=>x is String&&RegExp(r'^!?[a-z][a-z0-9_]{0,47}$').hasMatch(x)&&!RegExp(r'[\r\n]').hasMatch(x);String opposite(String x)=>x.startsWith('!')?x.substring(1):'!$x';
    if(observations is! List||observations.length>64||!observations.every(literal)||hypotheses is! List||hypotheses.isEmpty||hypotheses.length>16)return bad;
    final obs=observations.cast<String>().toSet(),seen=<String>{},rows=<Map<String,dynamic>>[];
    for(final h in hypotheses){if(h is! Map||h.length!=2||!h.containsKey('id')||!h.containsKey('predictions')||!literal(h['id'])||(h['id'] as String).startsWith('!')||!seen.add(h['id'] as String))return bad;final p=h['predictions'];if(p is! List||p.isEmpty||p.length>16||!p.every(literal)||p.toSet().length!=p.length||p.any((x)=>p.contains(opposite(x as String))))return bad;final pred=p.cast<String>();rows.add({'id':h['id'],'matched':pred.where(obs.contains).toList()..sort(),'opposed':pred.where((x)=>obs.contains(opposite(x))).toList()..sort(),'unknown':pred.where((x)=>!obs.contains(x)&&!obs.contains(opposite(x))).toList()..sort()});}
    if(obs.any((x)=>obs.contains(opposite(x))))return {'status':'conflict','reason':'inconsistent_observations'};rows.sort((a,b)=>(a['id'] as String).compareTo(b['id'] as String));return {'status':'comparison','hypotheses':rows,'interpretation':'observed_prediction_alignment_only_not_causal_or_statistical_proof'};
  }
  static bool practiceRequest(String q)=>RegExp(r'^practice calculations\s*:',caseSensitive:false).hasMatch(q.trim());
  static Map<String,dynamic>? checkedPractice(String q,{bool plus=false}){
    if(!practiceRequest(q))return null;if(!plus)return {'status':'restricted'};final bad={'status':'unsupported'};
    if(q.length>300||RegExp(r'[\x00-\x1f\x7f]').hasMatch(q))return bad;
    final m=RegExp(r'^practice calculations\s*:\s*([^;]{1,100});\s*x\s*=\s*(-?\d{1,5}(?:\s*,\s*-?\d{1,5}){1,5})$',caseSensitive:false).firstMatch(q.trim());
    if(m==null||!RegExp(r'\bx\b').hasMatch(m[1]!))return bad;final xs=m[2]!.split(',').map((x)=>int.parse(x.trim())).toList();if(xs.toSet().length!=xs.length)return bad;
    final items=<Map<String,dynamic>>[];for(final x in xs){final question='calculate ${m[1]!.trim()} where x=$x',r=answer(question,plus:true,strict:true);final v=r?['value'];if(r?['status']!='ok'||v is! num||!v.isFinite||r?['unit']!=null||v.abs()>1e12)return bad;final key=v.toString();if(answer('verify $question; result: $key',plus:true)?['status']!='match')return bad;items.add({'kind':'calculation','question':question,'answer':key,'options':<String>[]});}return {'status':'ok','items':items};
  }
  static Map<String,dynamic>? workedCalculation(String q){
    if(!RegExp(r'^worked calculation\s*:',caseSensitive:false).hasMatch(q.trim()))return null;
    final bad={'status':'unsupported','message':'Give 2–6 unique scalar assignments in order, with every intermediate used and the final result last. Example: worked calculation: revenue=80*12; cost=650; profit=revenue-cost. No result is assumed.'};
    if(q.length>300||RegExp(r'[\x00-\x1f\x7f]').hasMatch(q))return bad;
    final rows=q.trim().replaceFirst(RegExp(r'^worked calculation\s*:\s*',caseSensitive:false),'').replaceFirst(RegExp(r'\?$'),'').split(';');if(rows.length<2||rows.length>6)return bad;
    const reserved={'pi','e','sqrt','abs','sin','cos','tan','ln','log','log10','exp','floor','ceil','constructor','prototype','__proto__'};
    final values=<String,num>{},used=<String>{},steps=<Map<String,dynamic>>[];
    for(final row in rows){final m=RegExp(r'^([a-z][a-z0-9_]{0,11})\s*=\s*([a-z0-9_.()+*/%^ \t-]{1,100})$',caseSensitive:false).firstMatch(row.trim());if(m==null)return bad;final name=m[1]!,expr=m[2]!.trim();if(name!=name.toLowerCase()||values.containsKey(name)||reserved.contains(name))return bad;
      final deps=RegExp(r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[A-Za-z][A-Za-z0-9_]*').allMatches(expr).map((m)=>m[0]!).where((t)=>RegExp(r'^[A-Za-z]').hasMatch(t)).toSet().toList();if(deps.any((t)=>!values.containsKey(t)))return bad;
      final bindings=deps.map((t)=>'$t=${values[t]}').join(','),question='calculate $expr${bindings.isEmpty?'':' where $bindings'}',r=answer(question,strict:true);final v=r?['value'];if(r?['status']!='ok'||r?['unit']!=null||v is! num||!v.isFinite||v.abs()>1e12||answer('verify $question; result: $v',plus:true)?['status']!='match')return bad;
      used.addAll(deps);values[name]=v;steps.add({'name':name,'expression':expr,'value':v,'dependencies':deps});}
    if(steps.take(steps.length-1).any((s)=>!used.contains(s['name'])))return bad;
    String fmt(num v)=>double.parse(v.toStringAsPrecision(10)).toString();
    return {'status':'comparison','value':steps.last['value'],'steps':steps,'message':'${steps.map((s)=>"${s['name']} = ${s['expression']} = ${fmt(s['value'] as num)}").join('; ')}. These are checked numerical steps from the supplied formulas and values. Units, theory applicability and real-world assumptions were not established.'};
  }
  static Map<String,dynamic>? workedScenario(String source,String follow){
    final m=RegExp(r'^what if ([a-z][a-z0-9_]{0,11})\s*=\s*([+-]?(?:\d{1,9}(?:\.\d{1,6})?|\.\d{1,6}))\??$',caseSensitive:false).firstMatch(follow.trim());if(m==null||source.length>300)return null;final base=workedCalculation(source);if(base==null)return null;
    final bad={'status':'unsupported','message':'Choose an explicit numerical input from the immediately preceding worked calculation. A derived formula cannot be replaced by an assumed value.'};if(base['status']!='comparison')return bad;final name=m[1]!.toLowerCase(),steps=(base['steps'] as List).cast<Map<String,dynamic>>(),matches=steps.where((s)=>s['name']==name).toList();if(matches.length!=1||!RegExp(r'^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$').hasMatch(matches.single['expression'] as String))return bad;
    final changed='worked calculation: ${steps.map((s)=>"${s['name']}=${s['name']==name?m[2]:s['expression']}").join('; ')}',r=workedCalculation(changed);if(r?['status']!='comparison')return {'status':'unsupported','message':'The hypothetical input makes the supplied calculation unsupported or undefined. No scenario result is assumed.'};
    final result=r!;return {...result,'message':"Original ${steps.last['name']} = ${base['value']}. Assuming only $name = ${m[2]}: ${result['message']} This is a hypothetical calculation, not a prediction."};
  }
  static Map<String,dynamic>? structuredComparison(String q){
    final worked=workedCalculation(q);if(worked!=null)return worked;
    if(q.length>300||RegExp(r'[\x00-\x1f\x7f]').hasMatch(q))return null;q=q.trim().toLowerCase();
    List<int>? ints(String s)=>RegExp(r'^-?\d{1,7}(?:\s*,\s*-?\d{1,7})*$').hasMatch(s.trim())?s.split(',').map((x)=>int.parse(x.trim())).toList():null;
    List<List<String>> pairs(String s,String op)=>s.split(',').map((x)=>x.trim().split(op).map((y)=>y.trim()).toList()).toList();Map<String,dynamic> bad(String text)=>{'status':'unsupported','message':text};
    var m=RegExp(r'^(?:what is the )?percentage change from ([0-9]{1,7}(?:\.[0-9]{1,4})?) to ([0-9]{1,7}(?:\.[0-9]{1,4})?)\??$').firstMatch(q);
    if(m!=null){if(double.parse(m[1]!)<=0)return bad('A positive initial value is required for this percentage-change interpretation.');final question='calculate ((${m[2]}-${m[1]})/${m[1]})*100',r=answer(question,plus:true,strict:true);final v=r?['value'];if(r?['status']!='ok'||v is! num||!v.isFinite||answer('verify $question; result: $v',plus:true)?['status']!='match')return bad('Unable to verify percentage change.');return {'status':'comparison','value':v,'message':'Percentage change = (new − initial) / initial × 100 = ${double.parse(v.toStringAsPrecision(10))}%. A descriptive comparison of supplied values, not a causal or future prediction.'};}
    m=RegExp(r'^(?:compare proportions:\s*|compare )(\d{1,6}) (?:of|out of) (\d{1,6}) (?:vs|versus|with) (\d{1,6}) (?:of|out of) (\d{1,6})\??$').firstMatch(q);
    if(m!=null){final a=int.parse(m[1]!),n=int.parse(m[2]!),b=int.parse(m[3]!),k=int.parse(m[4]!);if(n==0||k==0||a>n||b>k)return bad('Give two valid sample counts and positive totals. No proportion was inferred.');final diff=a*k-b*n,den=n*k;String fmt(num x){final v=(x*10000+0.5).floor()/10000;return v==0?'0':v==v.toInt()?v.toInt().toString():v.toString();}return {'status':'comparison','first_count':a,'first_total':n,'second_count':b,'second_total':k,'difference_numerator':diff,'difference_denominator':den,'higher':diff>0?'first':diff<0?'second':'equal','interpretation':'descriptive_proportions_only_not_population_inference','message':"First sample: $a/$n = ${fmt(100*a/n)}%; second: $b/$k = ${fmt(100*b/k)}%. Difference (first minus second): ${fmt(100*diff/den)} percentage points. ${diff==0?'The observed proportions are equal.':'The ${diff>0?'first':'second'} sample has the higher observed proportion.'} This describes only the supplied counts; sampling, measurement and alternative explanations must be assessed before making a population or causal claim."};}
    m=RegExp(r'^compare samples:\s*(.+?)\s+vs\s+(.+?)\??$').firstMatch(q);
    if(m!=null){final r=compareExplicitSamples(ints(m[1]!),ints(m[2]!));if(r['status']!='comparison')return bad('Supply two lists of 1–12 bounded integers. No sample result was inferred.');return {...r,'message':"First sample: ${r['left_sum']}/${r['left_n']}; second: ${r['right_sum']}/${r['right_n']}. Difference (first minus second): ${r['difference_numerator']}/${r['difference_denominator']}. ${r['higher']=='equal'?'The sample means are equal.':'The ${r['higher']} sample has the higher mean.'} This describes only the supplied samples; no population trend or causal claim follows."};}
    m=RegExp(r'^(?:analogy|compare relationships):\s*(.+?)\s+vs\s+(.+?);\s*map\s+(.+?)\??$').firstMatch(q);
    if(m!=null){final r=compareExplicitAnalogy(pairs(m[1]!,'>'),pairs(m[2]!,'>'),pairs(m[3]!,'='));if(r['status']!='comparison')return bad('Give two directed relation sets and a complete one-to-one map. No analogy was inferred.');String show(String k){final xs=r[k] as List;return xs.isEmpty?'none':xs.map((x)=>(x as List).join(' > ')).join(', ');}return {...r,'message':"Mapped relations in common: ${show('matched')}. Missing in the second set: ${show('unmatched')}. Additional second-set relations: ${show('extra')}. This compares only your supplied structure; it does not transfer other properties or prove an analogy in reality."};}
    m=RegExp(r'^compare options:\s*(.+?);\s*weights\s*=\s*(.+?);\s*minimums\s*=\s*(.+?)\??$').firstMatch(q);
    if(m!=null){final entries=m[1]!.split(';').map((x)=>x.trim().split('=')).toList();if(entries.any((x)=>x.length!=2)||entries.map((x)=>x[0].trim()).toSet().length!=entries.length)return bad('Give uniquely named options, weights and minimums. No choice was inferred.');final r=compareExplicitOptions({for(final e in entries)e[0].trim():ints(e[1])},ints(m[2]!),ints(m[3]!));if(r['status']!='comparison')return bad('Give comparable benefit scores, nonnegative weights and a minimum for each criterion. No choice was inferred.');final best=r['best'] as List;return {...r,'message':'${(r['options'] as List).map((x)=>"${x['id']}: weighted score ${x['score']}${x['eligible']==true?'':' (excluded by minimums ${(x['failed_criteria'] as List).join(', ')})'}").join('; ')}. ${best.isNotEmpty?'Best eligible under supplied weights: ${best.join(', ')}.':'No option satisfies every minimum.'} All scores are assumed comparable benefits; this is not an independent recommendation.'};}
    m=RegExp(r'^(?:test explanations|which explanation fits|compare explanations):\s*observed\s+(.+?);\s*(.+?)\??$').firstMatch(q);
    if(m!=null){List<String> literals(String s)=>s.split(RegExp(r'\s+and\s+|,\s*')).map((x)=>x.trim().replaceFirst(RegExp(r'^not '),'!').replaceAll(' ','_')).toList();final h=m[2]!.split(';').map((x)=>RegExp(r'^([a-z][a-z0-9_]{0,23})\s+predicts\s+(.+)$').firstMatch(x.trim())).toList();if(h.any((x)=>x==null))return bad('State observations and each hypothesis prediction explicitly.');final r=compareEvidenceHypotheses(literals(m[1]!),h.map((x)=>{'id':x![1],'predictions':literals(x[2]!)}).toList());if(r['status']=='unsupported')return bad('Invalid or oversized observations or predictions; no conclusion was inferred.');if(r['status']=='conflict')return {...r,'message':'The supplied observations conflict. No hypothesis comparison was published.'};String show(Object? v){final xs=v as List;return xs.isEmpty?'none':xs.map((x)=>(x as String).replaceFirst(RegExp(r'^!'),'not ').replaceAll('_',' ')).join(', ');}return {...r,'message':'${(r['hypotheses'] as List).map((x)=>"${x['id']}: supported observations ${show(x['matched'])}; opposed ${show(x['opposed'])}; not observed ${show(x['unknown'])}.").join(' ')} Prediction alignment alone cannot establish a cause or probability.'};}
    if(RegExp(r'^(compare samples|compare options|compare proportions|analogy|compare relationships|test explanations|which explanation fits|compare explanations):').hasMatch(q))return bad('Supply the complete comparison, with all relevant data and assumptions. No conclusion was inferred.');return null;
  }
  // R321: bounded discipline-specific case analysis. No factual or provider inference.
  static bool disciplineRequest(String q)=>RegExp(r'^academic case\s*:',caseSensitive:false).hasMatch(q.trim());
  static Map<String,dynamic>? disciplineCase(String input,{required bool plus}){
    if(!disciplineRequest(input))return null;
    if(!plus)return {'status':'restricted','message':'Current Plus access is required for multidisciplinary case analysis.'};
    Map<String,dynamic> bad()=>{'status':'unsupported','message':'Use an academic case command with its exact named integer inputs (see Local compound study requests). No facts or results were inferred.'};
    final q=input.trim();if(q.length>300||RegExp(r'[^\x20-\x7e]').hasMatch(q))return bad();
    final m=RegExp(r'^academic case\s*:\s*([a-z-]+)\s*;\s*(.+)$',caseSensitive:false).firstMatch(q);if(m==null)return bad();
    final values=<String,int>{},fields=m[2]!.split(',');if(fields.length>8)return bad();
    for(final f in fields){final p=RegExp(r'^\s*([a-z][a-z0-9_]*)\s*=\s*(-?\d{1,7})\s*$').firstMatch(f);if(p==null||values.containsKey(p[1]!))return bad();values[p[1]!]=int.parse(p[2]!);}
    String fmt(num x){if(x.abs()>=1e9){return x.toStringAsFixed(6).replaceFirst(RegExp(r'0+$'),'').replaceFirst(RegExp(r'\.$'),'');}final v=(x*1e6+0.5).floor()/1e6;return v==v.roundToDouble()?v.toInt().toString():v.toString();}
    String? run(){switch(m[1]!.toLowerCase()){
      case 'politics-majority':{if(values.length!=3||!["seats", "yes", "threshold"].every((k)=>values.containsKey(k)))return null;final seats=values['seats']!,yes=values['yes']!,threshold=values['threshold']!;if(!(seats>0&&yes>=0&&yes<=seats&&threshold>=1&&threshold<=100))return null;final needed=(seats*threshold/100).ceil();return "Required votes: $needed; yes votes: $yes; ${yes>=needed?'threshold met':'threshold not met'}. Margin relative to threshold: ${yes-needed}. The stated percentage applies to all seats, not votes cast; other constitutional rules are not supplied.";}
      case 'ir-game':{if(values.length!=8||!["cc_a", "cc_b", "cd_a", "cd_b", "dc_a", "dc_b", "dd_a", "dd_b"].every((k)=>values.containsKey(k)))return null;final cc_a=values['cc_a']!,cc_b=values['cc_b']!,cd_a=values['cd_a']!,cd_b=values['cd_b']!,dc_a=values['dc_a']!,dc_b=values['dc_b']!,dd_a=values['dd_a']!,dd_b=values['dd_b']!;final a=[[cc_a,cd_a],[dc_a,dd_a]],b=[[cc_b,cd_b],[dc_b,dd_b]],eq=<String>[];for(var i=0;i<2;i++){for(var j=0;j<2;j++){if(a[i][j]>=a[1-i][j]&&b[i][j]>=b[i][1-j])eq.add("${i==0?'C':'D'}/${j==0?'C':'D'}");}}return "Pure Nash equilibria: ${eq.isEmpty?'none':eq.join(', ')}. Joint payoff CC: ${cc_a+cc_b}; DD: ${dd_a+dd_b}. C and D are the supplied strategies; unilateral deviations are tested for both players. Payoffs are stipulated, not predictions about real states.";}
      case 'history-witness':{if(values.length!=5||!["event", "first", "second", "independent", "agreement"].every((k)=>values.containsKey(k)))return null;final event=values['event']!,first=values['first']!,second=values['second']!,independent=values['independent']!,agreement=values['agreement']!;if(!(event>=1&&event<=2100&&first>=event&&first<=2100&&second>=event&&second<=2100&&(independent==0||independent==1)&&(agreement==0||agreement==1)))return null;return "First account lag: ${first-event} years; second account lag: ${second-event} years. ${agreement==0?'Accounts conflict on the stated claim; compare provenance and wording.':independent==1?'Reported agreement between independent accounts supports corroboration, subject to authentication.':'Reported agreement may reflect common dependence; it is not independent corroboration.'} Temporal proximity alone does not establish accuracy. No historical fact has been verified.";}
      case 'philosophy-definition':{if(values.length!=4||!["both", "criterion_only", "concept_only", "neither"].every((k)=>values.containsKey(k)))return null;final both=values['both']!,criterion_only=values['criterion_only']!,concept_only=values['concept_only']!,neither=values['neither']!;if(!(both>=0&&criterion_only>=0&&concept_only>=0&&neither>=0&&both+criterion_only+concept_only+neither>0))return null;return "Counterexamples to necessity: $concept_only; counterexamples to sufficiency: $criterion_only. ${concept_only>0?'Necessity is refuted in the stipulated cases.':'No observed counterexample to necessity; universal necessity is not proven.'} ${criterion_only>0?'Sufficiency is refuted in the stipulated cases.':'No observed counterexample to sufficiency; universal sufficiency is not proven.'} This assumes the case classifications supplied by the student.";}
      case 'ethics-welfare':{if(values.length!=4||!["a1", "a2", "b1", "b2"].every((k)=>values.containsKey(k)))return null;final a1=values['a1']!,a2=values['a2']!,b1=values['b1']!,b2=values['b2']!;final at=a1+a2,bt=b1+b2,am=math.min(a1,a2),bm=math.min(b1,b2);String rank(num x,num y)=>x>y?'A':x<y?'B':'tie';return "Total-welfare comparison: ${rank(at,bt)} (A=$at, B=$bt); maximin comparison: ${rank(am,bm)} (A=$am, B=$bm). ${rank(at,bt)==rank(am,bm)?'Both stated criteria agree.':'The criteria differ; the choice depends on the adopted ethical premise.'} Equal group weights and comparable utility units are stipulated. Rights, consent and distribution within groups are not assessed.";}
      case 'sociology-strata':{if(values.length!=8||!["a1", "n1", "b1", "m1", "a2", "n2", "b2", "m2"].every((k)=>values.containsKey(k)))return null;final a1=values['a1']!,n1=values['n1']!,b1=values['b1']!,m1=values['m1']!,a2=values['a2']!,n2=values['n2']!,b2=values['b2']!,m2=values['m2']!;if(!(n1>0&&m1>0&&n2>0&&m2>0&&a1>=0&&a1<=n1&&b1>=0&&b1<=m1&&a2>=0&&a2<=n2&&b2>=0&&b2<=m2))return null;final pooled=(a1+a2)/(n1+n2)-(b1+b2)/(m1+m2),d1=a1/n1-b1/m1,d2=a2/n2-b2/m2;return "Pooled A-B: ${fmt(100*pooled)} percentage points; stratum 1: ${fmt(100*d1)}; stratum 2: ${fmt(100*d2)}. ${d1*pooled<0&&d2*pooled<0?'Both strata reverse the pooled association (Simpson reversal).':'No strict reversal in both strata.'} Observational associations do not establish causation.";}
      case 'psychology-trial':{if(values.length!=5||!["treatment", "nt", "control", "nc", "randomized"].every((k)=>values.containsKey(k)))return null;final treatment=values['treatment']!,nt=values['nt']!,control=values['control']!,nc=values['nc']!,randomized=values['randomized']!;if(!(nt>0&&nc>0&&treatment>=0&&treatment<=nt&&control>=0&&control<=nc&&(randomized==0||randomized==1)))return null;final t=treatment/nt,c=control/nc;return "Treatment outcome: ${fmt(100*t)}%; control outcome: ${fmt(100*c)}%; difference: ${fmt(100*(t-c))} percentage points. Relative risk: ${c==0?'undefined (zero control risk)':fmt(t/c)}. ${randomized==1?'Random allocation is reported; validity still depends on adherence, measurement and attrition.':'No random allocation reported; causal attribution is unsupported.'} This is not a diagnosis or clinical recommendation.";}
      case 'administration-capacity':{if(values.length!=5||!["backlog", "arrivals", "staff", "rate", "days"].every((k)=>values.containsKey(k)))return null;final backlog=values['backlog']!,arrivals=values['arrivals']!,staff=values['staff']!,rate=values['rate']!,days=values['days']!;if(!(backlog>=0&&arrivals>=0&&staff>=0&&staff<=100000&&rate>=0&&rate<=100000&&days>=1&&days<=365))return null;final capacity=staff*rate,processed=math.min(backlog+arrivals*days,capacity*days),end=backlog+arrivals*days-processed;return "Daily capacity: $capacity; daily arrivals: $arrivals; projected final backlog: $end. ${capacity>arrivals?'Capacity exceeds arrivals; existing backlog can shrink.':capacity==arrivals?'Capacity equals arrivals; existing backlog cannot shrink.':'Arrivals exceed capacity; backlog grows.'} Constant rates and immediately available daily work are assumed; service quality and variation are not measured.";}
      case 'law-elements':{if(values.length!=3||!["element1", "element2", "exception"].every((k)=>values.containsKey(k)))return null;final element1=values['element1']!,element2=values['element2']!,exception=values['exception']!;if(!([element1,element2,exception].every((x)=>[-1,0,1].contains(x))))return null;final result=element1==0||element2==0||exception==1?'rule does not apply':element1==1&&element2==1&&exception==0?'rule applies under the stipulated facts':'insufficient facts';return "Hypothetical rule (both elements required, no exception): $result. -1 means unknown, 0 means absent, 1 means present. No jurisdiction, statute or real legal conclusion is inferred.";}
      case 'religion-comparison':{if(values.length!=4||!["a_yes", "a_total", "b_yes", "b_total"].every((k)=>values.containsKey(k)))return null;final a_yes=values['a_yes']!,a_total=values['a_total']!,b_yes=values['b_yes']!,b_total=values['b_total']!;if(!(a_total>0&&b_total>0&&a_yes>=0&&a_yes<=a_total&&b_yes>=0&&b_yes<=b_total))return null;return "Recorded feature in sample A: ${fmt(100*a_yes/a_total)}%; sample B: ${fmt(100*b_yes/b_total)}%; difference: ${fmt(100*(a_yes/a_total-b_yes/b_total))} percentage points. ${a_yes>0&&a_yes<a_total?'A contains internal variation.':'A does not show variation in this sample.'} ${b_yes>0&&b_yes<b_total?'B contains internal variation.':'B does not show variation in this sample.'} Counts are user-supplied textual or practice observations; neither doctrinal truth nor representativeness is inferred.";}
      case 'geography-density':{if(values.length!=4||!["population_a", "area_a", "population_b", "area_b"].every((k)=>values.containsKey(k)))return null;final population_a=values['population_a']!,area_a=values['area_a']!,population_b=values['population_b']!,area_b=values['area_b']!;if(!(population_a>=0&&population_b>=0&&area_a>0&&area_b>0))return null;final a=population_a/area_a,b=population_b/area_b;return "Density A: ${fmt(a)} people/km²; density B: ${fmt(b)} people/km²; combined density: ${fmt((population_a+population_b)/(area_a+area_b))} people/km². ${a>b?'A is denser.':a<b?'B is denser.':'Equal density.'} Areas are disjoint and use km²; averages conceal internal spatial variation.";}
      case 'agriculture-water':{if(values.length!=5||!["crop_mm", "rain_mm", "soil_mm", "hectares", "efficiency"].every((k)=>values.containsKey(k)))return null;final crop_mm=values['crop_mm']!,rain_mm=values['rain_mm']!,soil_mm=values['soil_mm']!,hectares=values['hectares']!,efficiency=values['efficiency']!;if(!(crop_mm>=0&&crop_mm<=100000&&rain_mm>=0&&soil_mm>=0&&hectares>0&&hectares<=100000&&efficiency>0&&efficiency<=100))return null;final deficit=math.max(0,crop_mm-rain_mm-soil_mm),gross=deficit*10*hectares/(efficiency/100);return "Net deficit: $deficit mm; gross irrigation volume: ${fmt(gross)} m³. Uses 1 mm over 1 hectare = 10 m³ and the stated application efficiency. Effective rainfall and usable soil water are supplied; field scheduling, runoff and crop safety are not inferred.";}
      default:return null;}}
    final message=run();return message==null?bad():{'status':'ok','message':'Stipulated academic case. $message'};
  }
}
