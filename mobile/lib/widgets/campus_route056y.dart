import 'package:flutter/material.dart';

/// The popped result precedes removal of overlay entries. Keep caller-owned
/// controllers alive until the actual route has finished its reverse transition.
Future<T?> retainedCampusDialog<T>({required BuildContext context, required WidgetBuilder builder}) async {
  final navigator=Navigator.of(context,rootNavigator:true);
  final route=DialogRoute<T>(context:context,builder:builder,
    themes:InheritedTheme.capture(from:context,to:navigator.context));
  try{return await navigator.push(route);}finally{await route.completed;}
}

Future<T?> retainedCampusSheet<T>({required BuildContext context,required WidgetBuilder builder,
  bool isScrollControlled=false,bool? showDragHandle,bool useSafeArea=false,Color? backgroundColor}) async {
  ModalRoute<dynamic>? route;
  try{return await showModalBottomSheet<T>(context:context,isScrollControlled:isScrollControlled,
    showDragHandle:showDragHandle,useSafeArea:useSafeArea,backgroundColor:backgroundColor,
    builder:(ctx){route=ModalRoute.of(ctx);return builder(ctx);});}
  finally{final closing=route;if(closing!=null)await closing.completed;}
}
