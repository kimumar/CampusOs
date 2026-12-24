/// Local instructions for the existing account forms, not an authentication policy.
class AuthHelpM06 {
  static const Map<String, (String, List<String>)> guides = {
    'login': ('Sign in', ['Enter your registered email and password.', 'Tap Log in, or choose an available linked sign-in method.', 'Use Forgot password or Trouble signing in if needed.']),
    'register': ('Create account', ['Enter your email and a password meeting the displayed rules.', 'Confirm the password and add your referral code if you have one.', 'Tap Create account, then verify your email.']),
    'verify': ('Verify email', ['Enter the email used to register.', 'Enter the six-digit code from your verification email.', 'Tap Verify email. Use Resend verification email if the code is missing or expired.']),
    'resend': ('Resend verification', ['Enter your registered email.', 'Tap Resend email.', 'Check your inbox and spam folder, then use the latest code.']),
    'forgot': ('Forgot password', ['Enter your registered email.', 'Tap Send reset link.', 'Open the reset link from your email and follow the instructions.']),
    'reset': ('Reset password', ['Open the password reset link so its UID and token are available.', 'Enter and confirm a new password meeting the displayed rules.', 'Tap Reset password and sign in with the new password.']),
  };
  static (String, List<String>) forMode(String mode) => guides[mode] ?? guides['login']!;
}
