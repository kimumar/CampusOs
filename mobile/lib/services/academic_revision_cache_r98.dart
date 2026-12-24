import 'account_scope.dart';

/// In-memory, exact-input memoization. No persisted private data or hash collisions.
/// Unsupported or oversized inputs bypass the cache, never truncate evidence.
class AcademicRevisionCacheR98 {
  static const maxEntries = 24;
  static const maxUnits = 524288;
  static final _rows = <Object, (Object?, int)>{};
  static int _units = 0;
  static int _generation = -1;
  static int _privacyRevision=0;
  static int get privacyRevision=>_privacyRevision;
  static void clear() { _privacyRevision++; _rows.clear(); _units = 0; _generation = AccountScope.generation; }
  static void _measure(Object? value, List<int> cost, int depth) {
    if (depth > 24) throw const FormatException('Deep input');
    cost[0] += 8;
    if (cost[0] > maxUnits) throw const FormatException('Large input');
    if (value is String) { cost[0] += value.length * 2; if (cost[0] > maxUnits) throw const FormatException('Large string'); return; }
    if (value == null || value is bool || value is num || value is DateTime) return;
    if (value is List) {for(final v in value){_measure(v,cost,depth+1);}return;}
    if (value is Map) {for(final e in value.entries){_measure(e.key,cost,depth+1);_measure(e.value,cost,depth+1);}return;}
    if (value is Set<String>) {for(final v in value){_measure(v,cost,depth+1);}return;}
    throw const FormatException('Unsupported input');
  }
  // Stream exact typed inputs directly into a bounded buffer. No intermediate
  // deep input copy or recursive concatenation; unsupported input bypasses.
  static String _key(String operation,List<Object?> inputs) {
    final out=StringBuffer();var units=0;
    void write(String value){
      units+=value.length*2;
      if(units>maxUnits~/2)throw const FormatException('Large key');
      out.write(value);
    }
    void encode(Object? v,int depth){
      if(depth>24)throw const FormatException('Deep input');
      if(v==null){write('n;');return;}
      if(v is String){write('s${v.length}:');write(v);return;}
      if(v is bool){write(v?'b1;':'b0;');return;}
      if(v is int){write('i$v;');return;}
      if(v is double){write('d$v;');return;}
      if(v is DateTime){write('t${v.microsecondsSinceEpoch}:${v.isUtc}:${v.timeZoneOffset.inSeconds};');return;}
      if(v is List){write('l${v.length}:');for(final x in v){encode(x,depth+1);}return;}
      if(v is Set<String>){write('u${v.length}:');for(final x in v){encode(x,depth+1);}return;}
      if(v is Map){write('m${v.length}:');for(final e in v.entries){encode(e.key,depth+1);encode(e.value,depth+1);}return;}
      throw const FormatException('Unsupported revision input');
    }
    encode(operation,0);encode(inputs,0);return out.toString();
  }
  // Preserve runtime generic types used by callers; cached output containers are
  // cloned on write and read, and no mutable reference is shared with UI.
  static T memo<T>(String operation, List<Object?> inputs, T Function() compute, T Function(T) clone) {
    if(_generation!=AccountScope.generation)clear();
    if(!AccountScope.active)return compute();
    late final String key;
    try { key = _key(operation,inputs); }
    on FormatException { return compute(); }
    if(key.length*2 > maxUnits~/2)return compute();
    final hit=_rows.remove(key);
    if(hit!=null){_rows[key]=hit;return clone(hit.$1 as T);}
    final generation=AccountScope.generation;
    final result=compute();
    if(!AccountScope.active||AccountScope.generation!=generation)return result;
    try {
      final cost=[key.length*2];_measure(result,cost,0);
      final saved=clone(result);
      while(_rows.isNotEmpty&&(_rows.length>=maxEntries||_units+cost[0]>maxUnits)) {
        _units-=_rows.remove(_rows.keys.first)!.$2;
      }
      _rows[key]=(saved,cost[0]);_units+=cost[0];
    } on FormatException { /* Oversized result remains uncached. */ }
    return result;
  }
  static dynamic cloneValue(dynamic v) {
    if(v is Set<String>)return Set<String>.of(v);
    if(v is List<String>)return List<String>.of(v);
    if(v is List<int>)return List<int>.of(v);
    if(v is List<double>)return List<double>.of(v);
    if(v is List<Map<String,dynamic>>)return cloneRows(v);
    if(v is List)return v.map(cloneValue).toList();
    if(v is Map<String,dynamic>)return cloneMap(v);
    if(v is Map)return v.map((k,value)=>MapEntry(k,cloneValue(value)));
    return v;
  }
  static Map<String,dynamic> cloneMap(Map<String,dynamic> v)=>v.map((k,value)=>MapEntry(k,cloneValue(value)));
  static List<Map<String,dynamic>> cloneRows(List<Map<String,dynamic>> v)=>v.map(cloneMap).toList();
}
