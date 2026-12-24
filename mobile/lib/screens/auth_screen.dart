import '../core/app_theme.dart';
import 'dart:async';
import '../widgets/feature_help_m01.dart';
import '../core/auth_help_m06.dart';
import '../widgets/campus_route056y.dart';
import 'package:flutter/material.dart';
import '../core/biometric_presentation056.dart';
import '../services/auth_api.dart';
import '../services/trust052.dart';

class AuthScreen extends StatefulWidget {
  const AuthScreen({super.key, required this.onAuthenticated});
  final VoidCallback onAuthenticated;
  @override State<AuthScreen> createState() => _AuthScreenState();
}
class _AuthScreenState extends State<AuthScreen> {
  final email = TextEditingController(), password = TextEditingController(), confirm = TextEditingController();
  final uid = TextEditingController(), token = TextEditingController(), code = TextEditingController();
  final referral = TextEditingController();
  String mode = 'login', notice = '';
  bool busy = false, showPassword = false, replaceDeviceKey = false;
  Timer? _cooldownTicker;
  void _watchCooldown() {
    _cooldownTicker?.cancel();
    if (AuthApi.signInCooldownSeconds <= 0) return;
    _cooldownTicker = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (!mounted) { timer.cancel(); return; }
      setState(() {});
      if (AuthApi.signInCooldownSeconds <= 0) timer.cancel();
    });
  }
  BiometricKind056 biometricKind = BiometricKind056.generic;
  Future<void> loadBiometricKind() async {
    final kind = await CampusTrust.biometricKind();
    if (mounted) setState(() => biometricKind = kind);
  }
  @override void initState() {
    super.initState();
    loadBiometricKind();
    _watchCooldown();
    if (AuthApi.biometricRestoreNeedsSignIn) notice = 'Biometric unlock was cancelled or unavailable. Sign in normally to continue; your academic records remain safe.';
    if(AuthApi.savedSignInNeedsRetry) notice='Your sign-in is awaiting verification. Retry when the server is reachable; no password needs to be re-entered.';
    final url = Uri.base;
    final incomingRef = url.queryParameters['ref'];
    if (incomingRef != null && incomingRef.trim().isNotEmpty) {
      referral.text = incomingRef.trim().toUpperCase();
      mode = 'register';
    }
    final action = url.pathSegments.isEmpty ? '' : url.pathSegments.last;
    if (action == 'verify-email' || action == 'reset-password') {
      mode = action == 'verify-email' ? 'verify' : 'reset';
      uid.text = url.queryParameters['uid'] ?? '';
      token.text = url.queryParameters['token'] ?? '';
    }
  }
  @override void dispose() { _cooldownTicker?.cancel(); for (final c in [email,password,confirm,uid,token,code,referral]) { c.dispose(); } super.dispose(); }
  bool get passwordValid => password.text.length <= 1024 && password.text.length >= 10 && RegExp(r'[A-Z]').hasMatch(password.text) && RegExp(r'[a-z]').hasMatch(password.text) && RegExp(r'[0-9]').hasMatch(password.text) && RegExp(r'[^A-Za-z0-9]').hasMatch(password.text);
  void switchTo(String next) {
    if (busy) return;
    setState(() { mode=next; notice=''; showPassword=false; replaceDeviceKey=false; password.clear(); confirm.clear(); uid.clear(); token.clear(); code.clear(); });
  }
  Future<void> retryBiometricUnlock() async {
    if (busy) return;
    setState(() { busy=true; notice=''; });
    try {
      final restored = await AuthApi.restore();
      if (!mounted) return;
      if (restored) { widget.onAuthenticated(); return; }
      setState(() => notice='Biometric unlock did not complete. Retry if available, or sign in with your password or linked account.');
    } catch (_) {
      if (mounted) setState(() => notice='Unable to unlock the saved session. Sign in normally to continue.');
    } finally { if (mounted) setState(() => busy=false); }
  }
  Future<void> retrySavedSignIn() async {
    if(busy)return;
    setState(() {busy=true;notice='';});
    try{
      final restored=await AuthApi.restore();
      if(!mounted)return;
      if(restored){await enterVerifiedAccount();return;}
      setState(()=>notice=AuthApi.savedSignInNeedsRetry
        ? 'Saved sign-in is awaiting verification. Retry when the server is available.'
        : 'The saved session is unavailable. Sign in normally to continue.');
    } catch (_) {
      if(mounted)setState(()=>notice='Verification did not complete. Retry your saved sign-in.');
    } finally {if(mounted)setState(()=>busy=false);}
  }
  Future<void> enterVerifiedAccount() async {
    if (!mounted) return;
    final generation = AuthApi.sessionGeneration;
    try {
      if (await AuthApi.shouldOfferBiometric() && mounted) {
        final kind = await CampusTrust.biometricKind();
        if (!mounted || generation != AuthApi.sessionGeneration) return;
        setState(() => biometricKind = kind);
        final choice = await showDialog<bool>(context: context, barrierDismissible: false,
          builder: (ctx) => AlertDialog(
            icon: Icon(kind.icon),
            title: Text('Enable ${kind.label} unlock?'),
            content: const Text('Use your enrolled phone biometrics to unlock this saved session next time. Your password or linked sign-in method will still work.'),
            actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Not now')),
              TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('No thanks')),
              FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Enable'))],
          ));
        if (!mounted || generation != AuthApi.sessionGeneration) return;
        if (choice == true) {
          try { await AuthApi.setBiometric(true); }
          catch (_) {
            // A cancelled or failed native prompt is not a declined preference.
            if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('${kind.label} setup was not completed. You can try again in Account security.')));
          }
        } else if (choice == false) { await AuthApi.deferBiometric(); }
      } else if (AuthApi.biometricRecoveryNeeded && mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Your account is signed in. Biometric protection needs attention in Account security; this session will not be remembered.')));
      }
    } catch (_) { /* Optional onboarding cannot block verified sign-in. */ }
    if (mounted && generation == AuthApi.sessionGeneration) widget.onAuthenticated();
  }
  Future<Map<String,String>?> registrationProof() async {
          final docs=await AuthApi.registrationPolicies();
          if(!mounted)return null;
          final proof=<String,String>{};
          if(docs.isNotEmpty){
            final approved=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Review registration policies'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[for(final doc in docs)...[Text('${doc['title']} · version ${doc['version']}',style:Theme.of(ctx).textTheme.titleMedium),if(doc['current_price_disclosure'] is Map)...[for(final paragraph in ((doc['current_price_disclosure'] as Map)['paragraphs'] as List? ?? const [])) Text('$paragraph'),Text('${(doc['current_price_disclosure'] as Map)['notice']}')],SelectableText('${doc['body']}'),const Divider()]])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Acknowledge all displayed versions'))]));
            if(approved!=true||!mounted)return null;
            for(final doc in docs){proof['${doc['id']}']='${doc['document_sha256']}';}
          }
    return proof;
  }
  Future<void> submit() async {
    if (busy || (mode == 'login' && AuthApi.signInCooldownSeconds > 0)) return;
    if ((mode=='register' || mode=='reset') && !passwordValid) {setState(()=>notice='Use 10+ characters with uppercase, lowercase, a number and a symbol.');return;}
    if ((mode=='register'||mode=='reset') && password.text!=confirm.text) {setState(()=>notice='Passwords do not match.');return;}
    setState(() {busy=true;notice='';});
    try {
      String message='';
      switch (mode) {
        case 'login': await AuthApi.login(email.text.trim(),password.text); if(mounted)await enterVerifiedAccount(); return;
        case 'register':
          final proof=await registrationProof();
          if(proof==null||!mounted)return;
          message=await AuthApi.register(email.text.trim(),password.text,referralCode:referral.text,legalAcknowledgements:proof);break;
        case 'verify': message=uid.text.isNotEmpty&&token.text.isNotEmpty ? await AuthApi.verify(uid.text.trim(),token.text.trim()) : await AuthApi.verifyCode(email.text.trim(),code.text.trim()); break;
        case 'resend': message=await AuthApi.resend(email.text.trim()); break;
        case 'forgot': message=await AuthApi.resetRequest(email.text.trim()); break;
        case 'reset': message=await AuthApi.resetConfirm(uid.text.trim(),token.text.trim(),password.text); break;
      }
      if (mounted) setState(() {notice=message; if(mode=='register'||mode=='resend') {mode='verify';uid.clear();token.clear();code.clear();} else if(mode=='reset'||mode=='verify') {mode='login';uid.clear();token.clear();code.clear();} password.clear();confirm.clear();});
    } catch(e) {if(mounted){setState(() {notice=signInMessage(e);if(e is CampusAuthHttpException && (e.code=='email_verification_required'||e.code=='verification_delivery_failed')) {mode='verify';uid.clear();token.clear();password.clear();confirm.clear();}});_watchCooldown();}}
    finally {if(mounted)setState(()=>busy=false);}
  }
  Future<void> social(String provider) async {
    if(busy)return;setState((){busy=true;notice='';});
    try{
      String hint='';
      if(CampusTrust.enabled && CampusTrust.nativeKey && email.text.trim().isNotEmpty && await CampusTrust.hasRememberedKey(email.text)) {
        if(!mounted)return;
        final chosen=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title: const Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [Text("Choose the remembered account key"), SizedBox.shrink()]),content:Text('Use the saved device key for ${email.text.trim()}? Select the same account with $provider. This does not sign you in automatically.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Use current device key')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Use remembered key'))]));
        if(chosen==null)return;
        if(chosen)hint=email.text.trim();
      }
      final proof=mode=='register'?await registrationProof():<String,String>{};
      if(proof==null||!mounted)return;
      await AuthApi.providerLogin(provider,register:mode=='register',referralCode:referral.text,localEmailHint:hint,legalAcknowledgements:proof);if(mounted)await enterVerifiedAccount();
    }
    catch(e){if(mounted)setState(()=>notice=e.toString());}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> cleanupKey() async {
    if(busy || email.text.trim().isEmpty)return;
    setState(()=>busy=true);
    try{
      final address=email.text.trim();final aliases=await CampusTrust.obsoleteAliases(address);
      if(!mounted)return;
      if(aliases.isEmpty){setState(()=>notice='No obsolete generated keys recorded for this account.');return;}
      final selected=await showDialog<String>(context:context,builder:(ctx)=>SimpleDialog(title: const Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [Text("Retire an obsolete device key"), SizedBox.shrink()]),children:[const Padding(padding:EdgeInsets.all(16),child:Text('A key can be removed only after every server registration using it has been revoked. This is permanent for the key, not your academic data.')),for(var i=0;i<aliases.length;i++)SimpleDialogOption(onPressed:()=>Navigator.pop(ctx,aliases[i]),child:Text('Retire old key ${i+1}'))]));
      if(selected!=null && mounted){await AuthApi.retireObsoleteKey(address,selected);if(mounted)setState(()=>notice='Obsolete key retired.');}
    }catch(e){if(mounted)setState(()=>notice=e.toString());}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> recoverDevice({String? provider}) async {
    if(busy)return;
    if(provider==null && (email.text.trim().isEmpty || password.text.isEmpty)){setState(()=>notice='Enter your email and current password first.');return;}
    final controller=TextEditingController();
    setState(()=>busy=true);
    try {
      if(replaceDeviceKey)await AuthApi.prepareDeviceReplacement();
      if(provider==null) {
        await AuthApi.startDeviceRecovery(email.text.trim(),password.text);
      } else {
        await AuthApi.recoverWithProvider(provider);
      }
      if(!mounted)return;
      final value=await retainedCampusDialog<String>(context:context,builder:(ctx)=>AlertDialog(
        title:const Text('Recover device access'),
        content:Column(mainAxisSize:MainAxisSize.min,children:[const Text('Enter the recovery code sent to your verified email. This revokes every other device and online session.'),TextField(controller:controller,obscureText:true,decoration:const InputDecoration(labelText:'One-time recovery code'))]),
        actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,controller.text.trim()),child:const Text('Recover'))]));
      if(value!=null && value.isNotEmpty && mounted){if(provider==null) {await AuthApi.finishDeviceRecovery(email.text.trim(),password.text,value);} else {await AuthApi.recoverWithProvider(provider,code:value);}if(mounted)await enterVerifiedAccount();}
    } catch(e){if(mounted)setState(()=>notice=e.toString());}
    finally{controller.dispose();if(mounted)setState(()=>busy=false);}
  }
  String signInMessage(Object error) {
    final message=error.toString().replaceFirst('Exception: ','');
    if (message.toLowerCase().contains('credentials/device proof')) {
      return 'Could not sign in. Check your email and password. If they are correct, open Trouble signing in? for account recovery.';
    }
    return message;
  }
  Widget field(TextEditingController controller, String label, {bool secret=false,TextInputType? keyboard}) {
    final colors=Theme.of(context).colorScheme;
    return Padding(
      padding:const EdgeInsets.only(bottom:14),
      child:TextField(
        controller:controller,enabled:!busy,keyboardType:keyboard,
        obscureText:secret&&!showPassword,onChanged:(_)=>setState((){}),
        decoration:InputDecoration(
          labelText:label,
          border:OutlineInputBorder(borderRadius:BorderRadius.circular(18)),
          filled:true,fillColor:colors.surfaceContainerHighest,
          suffixIcon:secret?IconButton(
            tooltip:showPassword?'Hide password':'Show password',
            onPressed:busy?null:()=>setState(()=>showPassword=!showPassword),
            icon:Icon(showPassword?Icons.visibility_off_outlined:Icons.visibility_outlined),
          ):null,
        ),
      ),
    );
  }
  @override Widget build(BuildContext context) {
    final theme=Theme.of(context);
    final colors=theme.colorScheme;
    final reducedMotion=MediaQuery.disableAnimationsOf(context) || MediaQuery.accessibleNavigationOf(context);
    final registration=mode=='register', login=mode=='login', reset=mode=='reset';
    final needsEmail=login||registration||mode=='resend'||mode=='forgot';
    final needsToken=reset;
    final title={'login':'Welcome back','register':'Create your account','verify':'Verify your email','resend':'Resend verification','forgot':'Forgot password?','reset':'Choose a new password'}[mode]!;
    final subtitle={'login':'Continue your academic journey.','register':'Build better study habits with Campus Walk.','verify':uid.text.isNotEmpty&&token.text.isNotEmpty?'Confirm the email verification link.':'Enter the 6-digit code from your email.','resend':'We will send a fresh six-digit code.','forgot':'We will send you a password reset link.','reset':'Secure your account with a new password.'}[mode]!;
    return Scaffold(body:DecoratedBox(
      decoration:BoxDecoration(gradient:CampusTheme.authGradient(context)),
      child:SafeArea(child:Center(child:ConstrainedBox(constraints:const BoxConstraints(maxWidth:500),child:SingleChildScrollView(padding:const EdgeInsets.symmetric(horizontal:20,vertical:28),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
      TweenAnimationBuilder<double>(
        tween:Tween(begin:reducedMotion?1.0:0.0,end:1.0),
        duration:reducedMotion?Duration.zero:const Duration(milliseconds:480),
        curve:Curves.easeOutCubic,
        builder:(context,value,child)=>Opacity(opacity:value,child:Transform.translate(offset:Offset(0,12*(1-value)),child:child)),
        child:Column(children:[
          Image.asset('assets/branding/campus_walk_mark.png',cacheWidth:256,height:78,fit:BoxFit.contain),
          const SizedBox(height:12),
          Text('Campus Walk',textAlign:TextAlign.center,style:theme.textTheme.headlineMedium?.copyWith(fontWeight:FontWeight.w800,color:colors.onSurface)),
          const SizedBox(height:6),
          Text('Your Walkway to Success',textAlign:TextAlign.center,style:theme.textTheme.titleMedium?.copyWith(color:colors.onSurfaceVariant,fontWeight:FontWeight.w600)),
        ]),
      ),
      const SizedBox(height:24),
      Card(elevation:0,color:colors.surface,shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(24),side:BorderSide(color:colors.outlineVariant)),child:Padding(padding:const EdgeInsets.all(20),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
      AnimatedSwitcher(duration:reducedMotion?Duration.zero:const Duration(milliseconds:200),layoutBuilder:(current,previous)=>current??const SizedBox.shrink(),child:Text(title,key:ValueKey(mode),style:theme.textTheme.headlineSmall?.copyWith(fontWeight:FontWeight.w700,color:colors.onSurface))),
      if (!login) FeatureHelpM01(feature: AuthHelpM06.forMode(mode).$1, steps: AuthHelpM06.forMode(mode).$2),
      const SizedBox(height:8),Text(subtitle,style:TextStyle(color:colors.onSurfaceVariant)),const SizedBox(height:24),
      if(login && AuthApi.savedSignInNeedsRetry) ...[
        OutlinedButton.icon(onPressed:busy?null:retrySavedSignIn,icon:const Icon(Icons.refresh),label:const Text('Retry saved sign-in')),
        const SizedBox(height:12),
      ],
      if(login && AuthApi.biometricRestoreNeedsSignIn && CampusTrust.localBiometrics) ...[
        OutlinedButton.icon(onPressed:busy?null:retryBiometricUnlock, icon:Icon(biometricKind.icon), label:Text('Retry ${biometricKind.label} unlock')),
        const SizedBox(height:12),
      ],
      if(needsEmail||mode=='verify')field(email,'Email address',keyboard:TextInputType.emailAddress),
      if(registration)field(referral,'University TV referral code (optional)'),
      if(mode=='verify' && (uid.text.isEmpty||token.text.isEmpty))field(code,'6-digit verification code',keyboard:TextInputType.number),
      if(needsToken)...[field(uid,'Verification UID'),field(token,'Verification token')],
      if(login||registration||reset)field(password,reset?'New password':'Password',secret:true),
      if(registration||reset)...[field(confirm,'Confirm password',secret:true),
        Text(passwordValid?'Password requirements satisfied':'10+ characters · uppercase · lowercase · number · symbol',style:TextStyle(fontSize:12,color:passwordValid?colors.primary:colors.onSurfaceVariant)),const SizedBox(height:12)],
      if(login)Align(alignment:Alignment.centerRight,child:TextButton(onPressed:()=>switchTo('forgot'),child:const Text('Forgot password?'))),
      if(login)TextButton(onPressed:busy?null:()=>switchTo('verify'),child:const Text('Verify your email')),
      const SizedBox(height:12),ConstrainedBox(constraints:const BoxConstraints(minHeight:54),child:FilledButton(onPressed:busy||(login&&AuthApi.signInCooldownSeconds>0)?null:submit,style:FilledButton.styleFrom(backgroundColor:colors.primary,foregroundColor:colors.onPrimary,shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(16))),child:Text(busy?'Please wait…':login&&AuthApi.signInCooldownSeconds>0?'Retry in ${AuthApi.signInCooldownSeconds}s':{'login':'Log in','register':'Create account','verify':'Verify email','resend':'Resend email','forgot':'Send reset link','reset':'Reset password'}[mode]!,style:const TextStyle(fontWeight:FontWeight.bold,fontSize:16)))),
      if((login||registration) && CampusTrust.googleAvailable) OutlinedButton(onPressed:busy?null:()=>social('google'),child:Text(registration?'Register with Google':'Sign in with Google')),
      if((login||registration) && CampusTrust.appleAvailable) OutlinedButton(onPressed:busy?null:()=>social('apple'),child:Text(registration?'Register with Apple':'Sign in with Apple')),
      if(login && CampusTrust.enabled) ExpansionTile(
        tilePadding:EdgeInsets.zero,childrenPadding:const EdgeInsets.only(bottom:8),
        title:const Text('Trouble signing in?'),
        children:[
      const Padding(padding: EdgeInsets.only(bottom: 8), child: Text('Use recovery if you have lost access to your trusted device. Follow the verified-email instructions. Replace or retire a key only when necessary.')),
      if(CampusTrust.enabled && CampusTrust.nativeKey)CheckboxListTile(value:replaceDeviceKey,onChanged:busy?null:(v)=>setState(()=>replaceDeviceKey=v??false),title:const Text('Replace a damaged device key'),subtitle:const Text('Use only if recovery instructions require a replacement. Your academic records remain on this device.')),
      if(CampusTrust.enabled && CampusTrust.nativeKey)TextButton(onPressed:busy||email.text.trim().isEmpty?null:cleanupKey,child:const Text('Remove an old device key')),
      if(CampusTrust.enabled)TextButton(onPressed:busy?null:()=>recoverDevice(),child:const Text('Recover access after losing a device')),
      if(CampusTrust.googleAvailable)TextButton(onPressed:busy?null:()=>recoverDevice(provider:'google'),child:const Text('Recover using linked Google account')),
      if(CampusTrust.appleAvailable)TextButton(onPressed:busy?null:()=>recoverDevice(provider:'apple'),child:const Text('Recover using linked Apple account')),
        ],
      ),
      if(notice.isNotEmpty)Padding(padding:const EdgeInsets.only(top:16),child:SelectableText(notice,style:TextStyle(color:colors.onSurface))),
      const SizedBox(height:20),if(login)Center(child:TextButton(onPressed:()=>switchTo('register'),child:const Text('New to Campus Walk? Create an account'))),
      if(registration)Center(child:TextButton(onPressed:()=>switchTo('login'),child:const Text('Already registered? Log in'))),
      if(!login&&!registration)Center(child:TextButton(onPressed:()=>switchTo('login'),child:const Text('Back to login'))),
      if(mode=='verify')Center(child:TextButton(onPressed:()=>switchTo('resend'),child:const Text('Resend verification email'))),
      if(reset)Padding(padding:EdgeInsets.only(top:12),child:Text('Password reset links are sent to your email.',textAlign:TextAlign.center,style:TextStyle(color:colors.onSurfaceVariant,fontSize:12))),
      ]))),
    ])))))));
  }
}
