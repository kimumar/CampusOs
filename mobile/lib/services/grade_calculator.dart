/// Pure weighted-grade calculations. Results are projections, not real grades.
class GradeCalculator {
  GradeCalculator._();
  static const fivePoint = <String, int>{'A': 5, 'B': 4, 'C': 3, 'D': 2, 'E': 1, 'F': 0};
  static const fourPoint = <String, int>{'A': 4, 'B': 3, 'C': 2, 'D': 1, 'F': 0};

  static double? weightedAverage(Iterable<(int, int)> entries) {
    var units = 0;
    var points = 0;
    for (final entry in entries) {
      if (entry.$1 <= 0 || entry.$2 < 0) continue;
      units += entry.$1;
      points += entry.$1 * entry.$2;
    }
    return units == 0 ? null : points / units;
  }

  /// Minimum weighted semester average implied by a user-entered target.
  /// This is arithmetic, not a forecast or an official grade.
  static Map<String,dynamic>? goalRequirement({required int scale,required double previous,required int previousUnits,required int currentUnits,required double target}) {
    if(!{4,5}.contains(scale)||!previous.isFinite||!target.isFinite||previous<0||previous>scale||target<0||target>scale||previousUnits<0||previousUnits>10000||(previousUnits==0&&previous!=0)||currentUnits<=0||currentUnits>10000)return null;
    final required=(target*(previousUnits+currentUnits)-previous*previousUnits)/currentUnits;
    final maximum=projectedCgpa(previousCgpa:previous,previousUnits:previousUnits,currentUnits:currentUnits,currentGradePoints:(scale*currentUnits).toDouble())!;
    return {'required_average':required<0?0.0:required,'maximum_cgpa':maximum,'feasible':required<=scale+1e-9,'current_units':currentUnits};
  }
  static double? projectedCgpa({
    required double previousCgpa,
    required int previousUnits,
    required int currentUnits,
    required double currentGradePoints,
  }) {
    if (previousUnits < 0 || currentUnits < 0 || previousCgpa < 0 || currentGradePoints < 0) return null;
    final total = previousUnits + currentUnits;
    return total == 0 ? null : (previousCgpa * previousUnits + currentGradePoints) / total;
  }
}
