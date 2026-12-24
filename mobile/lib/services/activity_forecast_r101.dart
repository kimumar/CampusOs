import 'dart:math' as math;

/// Local forecast of recorded study minutes, never grades or pass probability.
/// Weeks are complete seven-day bins, oldest first; zero is no *recorded* time.
class ActivityForecastR101 {
  static const insufficient = 1, changedRoutine = 2, worseThanBaseline = 3,
      poorCoverage = 4, available = 5, staleEvidence = 6, invalidEvidence = 7;
  static double _mean(List<int> v) => v.reduce((a,b)=>a+b)/v.length;
  static double _predict(List<int> v,int method) => method==0?v.last.toDouble():
      method==1?_mean(v.sublist(v.length-3)):(2*v.last+v[v.length-2])/3;

  /// Compatibility entry point: insufficient input has no evaluation.
  static Map<String,int>? evaluate(List<int> weeks,int activeDays){
    final result=assess(weeks,activeDays);
    return result['forecast_status']==insufficient?null:result;
  }

  /// The final four targets are untouched by model selection and range fitting.
  /// Earlier observed targets become history at the next rolling origin.
  static Map<String,int> assess(List<int> weeks,int activeDays){
    final n=weeks.length;
    if(n<10||n>12||activeDays<14||activeDays>n*7||
        weeks.any((v)=>v<0||v>10080)||weeks.first==0||
        weeks.where((v)=>v>0).length<n-2||activeDays<weeks.where((v)=>v>0).length||activeDays>weeks.where((v)=>v>0).length*7||activeDays>weeks.fold<int>(0,(sum,v)=>sum+v)){
      return {'forecast_status':insufficient,'history_weeks':n,'evidence_days':activeDays};
    }
    final testStart=n-4, calibrationStart=testStart-2;
    double error(int method,int start,int end){
      var total=0.0;
      for(var i=start;i<end;i++){
        total+=(_predict(weeks.sublist(0,i),method)-weeks[i]).abs();
      }
      return total/(end-start);
    }
    var method=0;
    for(var candidate=1;candidate<=2;candidate++){
      if(error(candidate,3,calibrationStart)<error(method,3,calibrationStart))method=candidate;
    }
    // Fit a conservative absolute residual radius using only the earlier
    // calibration targets. Never fit or widen it using validation targets.
    var radius=0;
    for(var i=calibrationStart;i<testStart;i++){
      radius=math.max(radius,(_predict(weeks.sublist(0,i),method).round()-weeks[i]).abs());
    }
    var covered=0;
    for(var i=testStart;i<n;i++){
      final point=_predict(weeks.sublist(0,i),method).round();
      if((point-weeks[i]).abs()<=radius)covered++;
    }
    final baseline=error(0,testStart,n),mae=error(method,testStart,n);
    final recent=_mean(weeks.sublist(n-2)),prior=_mean(weeks.sublist(n-6,n-2));
    final drift=(recent-prior).abs()>math.max(60,prior*0.5);
    final metrics={'history_weeks':n,'evidence_days':activeDays,'selection_weeks':calibrationStart-3,
      'calibration_weeks':2,'calibration_radius':radius,'validation_weeks':4,'holdout_covered':covered,
      'holdout_mae':mae.round(),'baseline_mae':baseline.round(),'method':method,'drift':drift?1:0};
    if(drift)return {...metrics,'forecast_status':changedRoutine};
    if(mae>baseline+0.00001)return {...metrics,'forecast_status':worseThanBaseline};
    if(covered<3)return {...metrics,'forecast_status':poorCoverage};
    final point=_predict(weeks,method).round().clamp(0,10080).toInt();
    return {...metrics,'forecast_status':available,'forecast_minutes':point,
      'empirical_low':math.max(0,point-radius),'empirical_high':math.min(10080,point+radius)};
  }

  /// Shared presentation for coach, report and assistant; no probabilistic claim.
  static String explanation(Map<String,int>? result){
    if(result==null||result['forecast_status']==null||result['forecast_status']==insufficient){
      final evidence=result==null||result['history_weeks']==null?'':' Recorded: ${result['history_weeks']} complete weeks, ${result['evidence_days']} active days.';
      return 'Forecast withheld: at least 10 complete weeks of recorded history, 14 active days and broadly distributed evidence are needed.$evidence';
    }
    if(result['forecast_status']==staleEvidence)return 'Forecast withheld: too few recently recorded study days to support a current outlook.';
    if(result['forecast_status']==invalidEvidence)return 'Forecast withheld: recorded study time exceeded a full day. Review the affected records; impossible totals are excluded from the descriptive pace.';
    final metrics='${result['history_weeks']} complete weeks, ${result['evidence_days']} active days. Range fitted on ${result['calibration_weeks']} earlier weeks; ${result['holdout_covered']}/${result['validation_weeks']} held-out weeks within that range. Mean absolute error ${result['holdout_mae']} min (last-week baseline ${result['baseline_mae']} min).';
    switch(result['forecast_status']){
      case changedRoutine:return 'Forecast withheld: your recent recorded study routine changed. $metrics';
      case worseThanBaseline:return 'Forecast withheld: the selected method did worse than the last-week baseline. $metrics';
      case poorCoverage:return 'Forecast withheld: historical range coverage was too low. $metrics';
      case available:return 'Next 7 days of recorded activity: ${result['forecast_minutes']} min; empirical range ${result['empirical_low']}–${result['empirical_high']} min. $metrics This small-sample range is not a probability, guarantee or grade prediction.';
      default:return 'Forecast unavailable; use recorded activity only.';
    }
  }
}
