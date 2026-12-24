/// Half-open local time window; no timezone assumptions or network dependency.
bool quietAt055n(int minute,int? start,int? end){
  if(minute<0||minute>=1440)throw ArgumentError('Invalid time');
  if(start==null&&end==null)return false;
  if(start==null||end==null||start<0||start>=1440||end<0||end>=1440||start==end)throw ArgumentError('Invalid quiet hours');
  return start<end?start<=minute&&minute<end:minute>=start||minute<end;
}
