import 'academic_revision_cache_r98.dart';

/// Explainable, local discovery over observed topic labels only. A concept match
/// is not proof of a prerequisite. No note bodies, external service or model.
class AcademicTopicDiscoveryR121 {
  static const _aliases = <String,String>{
    'ordinary differential equations':'ode', 'ordinary differential equation':'ode',
    'partial differential equations':'pde', 'partial differential equation':'pde',
    'linear algebra':'linearalgebra', 'matrix algebra':'linearalgebra',
    'differentiation':'derivative', 'derivatives':'derivative', 'derivative':'derivative',
    'integration':'integral', 'integrals':'integral',
    'probability distributions':'probabilitydistribution', 'probability distribution':'probabilitydistribution',
    'newtons laws':'newtonlaws', 'newton s laws':'newtonlaws',
    'kinematics':'motion', 'kinematic':'motion',
    'thermodynamics':'thermodynamics', 'thermodynamic':'thermodynamics',
    'heat transfer':'heattransfer', 'thermal transfer':'heattransfer',
    'finite element analysis':'finiteelement', 'finite element method':'finiteelement', 'fem':'finiteelement',
    'machine learning':'machinelearning', 'ml':'machinelearning',
    'artificial intelligence':'artificialintelligence',
    'object oriented programming':'oop', 'object oriented':'oop',
    'structured query language':'sql', 'relational databases':'relationaldatabase', 'relational database':'relationaldatabase',
    'cell division':'celldivision', 'cell membrane':'cellmembrane',
    'deoxyribonucleic acid':'dna', 'ribonucleic acid':'rna',
    'gross domestic product':'gdp', 'supply and demand':'supplydemand',
    'double entry bookkeeping':'doubleentry', 'double entry accounting':'doubleentry',
    'standard deviation':'standarddeviation', 'confidence interval':'confidenceinterval',
    'analysis of variance':'anova', 'analysis of covariance':'ancova',
  };
  static const _stop = {'a','an','the','of','and','or','for','to','in','on','with','from','into','by','at','as','is','are','be','how','what','why','study','topic','topics','chapter','part','unit','lesson','course','review','revision','practice','question','questions','general','introduction','introductory','intro','basic','basics','foundation','foundations','fundamentals','fundamental','advanced','applications','application','overview','principles','methods','method','analysis','theory','concepts','concept','systems','system','notes','exam','examples','example'};
  static String _text(Object? v)=>v is String?v.trim():'';
  static String _normalize(String s)=>s.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]+'),' ').trim();
  static Set<String> concepts(String label) {
    var normalized=' ${_normalize(label)} ';
    for(final e in _aliases.entries){normalized=normalized.replaceAll(' ${e.key} ',' ${e.value} ');}
    return normalized.split(' ').where((v)=>v.length>=3&&!_stop.contains(v)&&!RegExp(r'^\d+$').hasMatch(v)).toSet();
  }
  static int _level(String label){
    final words=_normalize(label).split(' ').toSet();
    final basic=words.intersection({'intro','introduction','introductory','basic','basics','foundation','foundations','fundamentals','fundamental'}).isNotEmpty;
    final advanced=words.contains('advanced');
    return basic==advanced?0:basic?-1:1;
  }
  static List<Map<String,dynamic>> discover(List<Map<String,dynamic>> topics,List<Map<String,dynamic>> links)=>AcademicRevisionCacheR98.memo('semantic-r121',[topics,links],()=>_discover(topics,links),AcademicRevisionCacheR98.cloneRows);
  static List<Map<String,dynamic>> _discover(List<Map<String,dynamic>> topics,List<Map<String,dynamic>> links){
    final edges=<String,Set<String>>{};
    for(final row in links.take(200)){if(row['confirmed']==true){final a=_text(row['from']),b=_text(row['to']);if(a.isNotEmpty&&b.isNotEmpty&&a!=b)(edges[a]??=<String>{}).add(b);}}
    final reachable=<String,Set<String>>{};
    for(final a in edges.keys){final seen=<String>{},pending=<String>[...edges[a]!];while(pending.isNotEmpty){final b=pending.removeLast();if(seen.add(b))pending.addAll(edges[b]??const <String>{});}reachable[a]=seen;}
    final nodes=<String,Map<String,dynamic>>{};
    for(final r in topics){final key=_text(r['key']),course=_text(r['course_id']),label=_text(r['topic']);if(key.isEmpty||course.isEmpty||label.isEmpty||label.length>160||r['sources'] is! List||(r['sources'] as List).isEmpty)continue;nodes.putIfAbsent(key,()=>r);}
    final keys=nodes.keys.toList()..sort();
    final tokenSets=<String,Set<String>>{};
    final index=<String,Map<String,List<String>>>{};
    // Suppress ubiquitous labels and bound pair work: at most 24 postings per
    // course/concept, with no misleading partial sample for generic concepts.
    for(final key in keys){final row=nodes[key]!,course=_text(row['course_id']);final tokens=concepts(_text(row['topic']));tokenSets[key]=tokens;final byToken=index.putIfAbsent(course,()=>{});for(final token in tokens){final posting=byToken.putIfAbsent(token,()=>[]);if(posting.length<25)posting.add(key);}}
    final best=<Map<String,dynamic>>[];
    for(final a in keys){final first=nodes[a]!,course=_text(first['course_id']),tokens=tokenSets[a]!;if(tokens.isEmpty)continue;
      final candidates=<String>{};
      for(final token in tokens){final posting=index[course]?[token]??[];if(posting.length<=24)candidates.addAll(posting.where((b)=>a.compareTo(b)<0));}
      for(final b in candidates){if(reachable[a]?.contains(b)==true||reachable[b]?.contains(a)==true)continue;final second=nodes[b]!,other=tokenSets[b]!;
        final common=tokens.intersection(other).where((t)=>(index[course]?[t]?.length??25)<=24).toList()..sort();
        if(common.isEmpty)continue;
        final similarity=common.length/(tokens.union(other).length);
        // One common concept is meaningful only when it accounts for at least
        // half the labels. Multi-concept matches still require substantial overlap.
        if(similarity<0.5)continue;
        final la=_level(_text(first['topic'])),lb=_level(_text(second['topic']));
        final from=la==-1&&lb==1?a:lb==-1&&la==1?b:null;
        final to=from==null?null:from==a?b:a;
        final row=<String,dynamic>{'a':a,'b':b,'concepts':common,'similarity':similarity,'from':from,'to':to,'review_needed':first['weak']==true||second['weak']==true,'evidence':from==null?'Related recorded topic labels; order unknown.':'Recorded introductory and advanced labels; suggested order is unverified.'};
        best.add(row);
        best.sort((x,y){final review=(y['review_needed']==true?1:0).compareTo(x['review_needed']==true?1:0);if(review!=0)return review;final score=(y['similarity'] as double).compareTo(x['similarity'] as double);if(score!=0)return score;final firstKey=_text(x['a']).compareTo(_text(y['a']));return firstKey!=0?firstKey:_text(x['b']).compareTo(_text(y['b']));});
        if(best.length>12)best.removeLast();
      }
    }
    return best;
  }
}
