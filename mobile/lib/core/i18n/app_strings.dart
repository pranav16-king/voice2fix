/// Supported citizen app languages.
enum AppLanguage {
  mr(
    code: 'mr',
    nativeName: 'मराठी',
    shortChip: 'मर',
    englishName: 'Marathi',
  ),
  en(
    code: 'en',
    nativeName: 'English',
    shortChip: 'EN',
    englishName: 'English',
  ),
  hi(
    code: 'hi',
    nativeName: 'हिंदी',
    shortChip: 'हिं',
    englishName: 'Hindi',
  );

  const AppLanguage({
    required this.code,
    required this.nativeName,
    required this.shortChip,
    required this.englishName,
  });

  final String code;
  final String nativeName;
  final String shortChip;
  final String englishName;

  bool get isDevanagari => this == AppLanguage.mr || this == AppLanguage.hi;

  static AppLanguage fromCode(String? code) {
    final normalized = (code ?? '').trim().toLowerCase();
    for (final lang in values) {
      if (lang.code == normalized) return lang;
    }
    return AppLanguage.en;
  }
}

/// Curated bilingual/trilingual UI strings (EN, MR, HI).
/// Dynamic user/backend text uses [TranslationService] (`/api/translate`).
class AppStrings {
  const AppStrings._(this.language);

  final AppLanguage language;

  static AppStrings of(AppLanguage language) => AppStrings._(language);

  String _pick({
    required String en,
    required String mr,
    required String hi,
  }) {
    switch (language) {
      case AppLanguage.en:
        return en;
      case AppLanguage.mr:
        return mr;
      case AppLanguage.hi:
        return hi;
    }
  }

  // Brand & Splash
  String get appName => 'Voice2Fix';

  String get tagline => _pick(
        en: 'Speak · Report · Resolve',
        mr: 'बोला · नोंदवा · सोडवा',
        hi: 'बोलें · दर्ज करें · सुलझाएं',
      );

  String get empoweringCitizens => _pick(
        en: 'Empowering Citizens...',
        mr: 'नागरिक सक्षमीकरण...',
        hi: 'नागरिक सशक्तिकरण...',
      );

  String get verifyingSession => _pick(
        en: 'Checking your session...',
        mr: 'तुमचे सत्र तपासत आहे...',
        hi: 'आपका सत्र जांचा जा रहा है...',
      );

  String get splashSystemTitle => _pick(
        en: 'Agentic AI Grievance System',
        mr: 'एजेंटिक AI तक्रार निवारण प्रणाली',
        hi: 'एजेंटिक AI शिकायत निवारण प्रणाली',
      );

  String get splashSystemSubtitle => _pick(
        en: 'Your Voice, Our Action',
        mr: 'तुमचा आवाज, आमची कृती',
        hi: 'आपकी आवाज़, हमारी कार्रवाई',
      );

  String get splashCardSpeak => _pick(
        en: 'Speak\nYour Grievance',
        mr: 'तुमची तक्रार\nबोला',
        hi: 'अपनी शिकायत\nबोलें',
      );

  String get splashCardTrack => _pick(
        en: 'Track\nYour Complaint',
        mr: 'तक्रार\nट्रॅक करा',
        hi: 'अपनी शिकायत\nट्रैक करें',
      );

  String get splashCardResolve => _pick(
        en: 'Get\nResolution',
        mr: 'त्वरित\nनिवारण मिळवा',
        hi: 'शीघ्र\nसमाधान पाएं',
      );

  String get splashCardUpdates => _pick(
        en: 'Real-Time\nUpdates',
        mr: 'रिअल-टाइम\nअपडेट्स',
        hi: 'रीयल-टाइम\nअपडेट',
      );

  String get splashInitializingAi => _pick(
        en: 'Initializing Agentic AI...',
        mr: 'एजेंटिक AI सुरू होत आहे...',
        hi: 'एजेंटिक AI शुरू हो रहा है...',
      );

  String get splashFooterMotto => _pick(
        en: 'A Smarter Grievance Redressal for a Better Tomorrow',
        mr: 'उज्ज्वल उद्यासाठी स्मार्ट तक्रार निवारण',
        hi: 'बेहतर कल के लिए स्मार्ट शिकायत निवारण',
      );

  // Navigation & Tabs
  String get navDashboard => _pick(
        en: 'Dashboard',
        mr: 'डॅशबोर्ड',
        hi: 'डैशबोर्ड',
      );

  String get navVoiceChat => _pick(
        en: 'Speak',
        mr: 'बोला',
        hi: 'बोलें',
      );

  String get navProfile => _pick(
        en: 'Profile',
        mr: 'प्रोफाइल',
        hi: 'प्रोफ़ाइल',
      );

  // Login
  String get signInHeader => _pick(
        en: 'Sign in to continue',
        mr: 'पुढे जाण्यासाठी साइन इन करा',
        hi: 'आगे बढ़ने के लिए साइन इन करें',
      );

  String get signInSubtitle => _pick(
        en: 'Report civic issues by voice or text and track resolution',
        mr: 'आवाज किंवा मजकुराद्वारे नागरी समस्या नोंदवा आणि स्थिती पहा',
        hi: 'आवाज़ या टेक्स्ट से नागरिक समस्याएं दर्ज करें और स्थिति देखें',
      );

  String get emailLabel => _pick(
        en: 'Email address',
        mr: 'ईमेल पत्ता',
        hi: 'ईमेल पता',
      );

  String get emailHint => 'name@example.com';

  String get passwordLabel => _pick(
        en: 'Password',
        mr: 'पासवर्ड',
        hi: 'पासवर्ड',
      );

  String get passwordHint => _pick(
        en: 'Enter your password',
        mr: 'तुमचा पासवर्ड टाका',
        hi: 'अपना पासवर्ड दर्ज करें',
      );

  String get rememberMe => _pick(
        en: 'Remember me',
        mr: 'लक्षात ठेवा',
        hi: 'मुझे याद रखें',
      );

  String get forgotPasswordLink => _pick(
        en: 'Forgot password?',
        mr: 'पासवर्ड विसरलात?',
        hi: 'पासवर्ड भूल गए?',
      );

  String get loginButton => _pick(
        en: 'Sign in',
        mr: 'साइन इन करा',
        hi: 'साइन इन करें',
      );

  String get noAccountPrompt => _pick(
        en: "Don't have an account?",
        mr: 'खाते नाही का?',
        hi: 'खाता नहीं है?',
      );

  String get createAccountLink => _pick(
        en: 'Create account',
        mr: 'नवीन खाते तयार करा',
        hi: 'नया खाता बनाएं',
      );

  String get showPasswordLabel => _pick(
        en: 'Show password',
        mr: 'पासवर्ड दाखवा',
        hi: 'पासवर्ड दिखाएं',
      );

  String get hidePasswordLabel => _pick(
        en: 'Hide password',
        mr: 'पासवर्ड लपवा',
        hi: 'पासवर्ड छिपाएं',
      );

  // Register
  String get createAccountTitle => _pick(
        en: 'Create account',
        mr: 'खाते तयार करा',
        hi: 'खाता बनाएं',
      );

  String get createAccountSubtitle => _pick(
        en: 'All four details below are required to register as a citizen',
        mr: 'नागरिक नोंदणीसाठी खालील चारही माहिती आवश्यक आहेत',
        hi: 'नागरिक पंजीकरण के लिए नीचे दी गई चारों जानकारी आवश्यक हैं',
      );

  String get fullNameLabel => _pick(
        en: 'Full name',
        mr: 'पूर्ण नाव',
        hi: 'पूरा नाम',
      );

  String get fullNameHint => _pick(
        en: 'Enter your full name',
        mr: 'तुमचे पूर्ण नाव टाका',
        hi: 'अपना पूरा नाम दर्ज करें',
      );

  String get mobileLabel => _pick(
        en: 'Mobile number',
        mr: 'मोबाइल क्रमांक',
        hi: 'मोबाइल नंबर',
      );

  String get mobileHint => '+91 98765 43210';

  String get confirmPasswordLabel => _pick(
        en: 'Confirm password',
        mr: 'पासवर्डची पुष्टी करा',
        hi: 'पासवर्ड की पुष्टि करें',
      );

  String get confirmPasswordHint => _pick(
        en: 'Re-enter your password',
        mr: 'पासवर्ड पुन्हा टाका',
        hi: 'पासवर्ड फिर से दर्ज करें',
      );

  String get passwordRuleHint => _pick(
        en: 'Minimum 8 characters',
        mr: 'किमान 8 अक्षरे आवश्यक',
        hi: 'कम से कम 8 अक्षर आवश्यक',
      );

  String get termsPrefix => _pick(
        en: 'I agree to the ',
        mr: 'मी मान्य करतो: ',
        hi: 'मैं सहमत हूं: ',
      );

  String get termsLink => _pick(
        en: 'Terms & Conditions',
        mr: 'नियम व अटी',
        hi: 'नियम और शर्तें',
      );

  String get termsAnd => _pick(
        en: ' and ',
        mr: ' आणि ',
        hi: ' और ',
      );

  String get privacyLink => _pick(
        en: 'Privacy Policy',
        mr: 'गोपनीयता धोरण',
        hi: 'गोपनीयता नीति',
      );

  String get termsSheetBody => _pick(
        en: 'Your mobile number and email are used only to authenticate your account and send grievance resolution updates. Sensitive reports protect your identity in officer queues.',
        mr: 'तुमचा मोबाइल क्रमांक व ईमेल केवळ खाते प्रमाणित करण्यासाठी आणि तक्रार निवारण अपडेट्स पाठवण्यासाठी वापरले जातात. संवेदनशील तक्रारींमध्ये तुमची ओळख सुरक्षित ठेवली जाते.',
        hi: 'आपका मोबाइल नंबर और ईमेल केवल आपके खाते की पुष्टि और शिकायत समाधान अपडेट भेजने के लिए उपयोग किए जाते हैं। संवेदनशील शिकायतों में आपकी पहचान सुरक्षित रखी जाती है।',
      );

  String get createAccountButton => _pick(
        en: 'Create account',
        mr: 'खाते तयार करा',
        hi: 'खाता बनाएं',
      );

  String get alreadyHaveAccount => _pick(
        en: 'Already have an account?',
        mr: 'आधीच खाते आहे का?',
        hi: 'क्या पहले से खाता है?',
      );

  String get signInLink => _pick(
        en: 'Sign in',
        mr: 'साइन इन करा',
        hi: 'साइन इन करें',
      );

  // Forgot & Reset Password
  String get resetPasswordTitle => _pick(
        en: 'Reset password',
        mr: 'पासवर्ड बदला',
        hi: 'पासवर्ड रीसेट करें',
      );

  String get resetStep1Subtitle => _pick(
        en: 'Enter your registered email address to receive a verification code via email',
        mr: 'ईमेलवर पडताळणी कोड मिळवण्यासाठी तुमचा नोंदणीकृत ईमेल पत्ता टाका',
        hi: 'ईमेल पर सत्यापन कोड प्राप्त करने के लिए अपना पंजीकृत ईमेल पता दर्ज करें',
      );

  String get resetStep2Subtitle => _pick(
        en: 'Enter the verification code sent to your email and set a new password',
        mr: 'ईमेलवर आलेला पडताळणी कोड टाका आणि नवीन पासवर्ड सेट करा',
        hi: 'अपने ईमेल पर आया सत्यापन कोड दर्ज करें और नया पासवर्ड सेट करें',
      );

  String get sendResetCodeButton => _pick(
        en: 'Send verification code',
        mr: 'पडताळणी कोड पाठवा',
        hi: 'सत्यापन कोड भेजें',
      );

  String get alreadyHaveCodeAction => _pick(
        en: 'Already have a code? Enter it now',
        mr: 'कोड आधीच मिळाला आहे का? आता टाका',
        hi: 'कोड पहले से है? अभी दर्ज करें',
      );

  String codeSentBanner(String email) => _pick(
        en: 'Verification code sent to $email. Check your inbox or spam folder.',
        mr: '$email वर पडताळणी कोड पाठवला आहे. इनबॉक्स किंवा स्पॅम फोल्डर तपासा.',
        hi: '$email पर सत्यापन कोड भेजा गया है। अपना इनबॉक्स या स्पैम फ़ोल्डर जांचें।',
      );

  String get changeEmailAction => _pick(
        en: 'Change email',
        mr: 'ईमेल बदला',
        hi: 'ईमेल बदलें',
      );

  String get verificationCodeLabel => _pick(
        en: 'Verification code',
        mr: 'पडताळणी कोड',
        hi: 'सत्यापन कोड',
      );

  String get verificationCodeHint => _pick(
        en: 'Enter 6-digit code',
        mr: '6-अंकी कोड टाका',
        hi: '6-अंकों का कोड दर्ज करें',
      );

  String get newPasswordLabel => _pick(
        en: 'New password',
        mr: 'नवीन पासवर्ड',
        hi: 'नया पासवर्ड',
      );

  String get confirmNewPasswordLabel => _pick(
        en: 'Confirm new password',
        mr: 'नवीन पासवर्डची पुष्टी करा',
        hi: 'नए पासवर्ड की पुष्टि करें',
      );

  String get resendCodeButton => _pick(
        en: 'Resend code',
        mr: 'कोड पुन्हा पाठवा',
        hi: 'कोड फिर से भेजें',
      );

  String resendCooldown(int seconds) => _pick(
        en: 'Resend in ${seconds}s',
        mr: '$seconds से. नंतर पुन्हा पाठवा',
        hi: '$seconds से. में फिर भेजें',
      );

  String get updatePasswordButton => _pick(
        en: 'Update password',
        mr: 'पासवर्ड अपडेट करा',
        hi: 'पासवर्ड अपडेट करें',
      );

  String get passwordUpdatedTitle => _pick(
        en: 'Password updated',
        mr: 'पासवर्ड अपडेट झाला',
        hi: 'पासवर्ड अपडेट हो गया',
      );

  String get passwordUpdatedBody => _pick(
        en: 'Your password has been reset. You can now sign in with your new credentials.',
        mr: 'तुमचा पासवर्ड बदलला गेला आहे. आता तुम्ही नवीन पासवर्डने साइन इन करू शकता.',
        hi: 'आपका पासवर्ड बदल दिया गया है। अब आप नए पासवर्ड से साइन इन कर सकते हैं।',
      );

  String get backToSignIn => _pick(
        en: 'Back to sign in',
        mr: 'साइन इनकडे परत जा',
        hi: 'साइन इन पर वापस जाएं',
      );

  // Validation messages
  String get errFullNameRequired => _pick(
        en: 'Full name is required',
        mr: 'पूर्ण नाव आवश्यक आहे',
        hi: 'पूरा नाम आवश्यक है',
      );

  String get errFullNameTooShort => _pick(
        en: 'Enter at least 2 characters',
        mr: 'किमान 2 अक्षरे टाका',
        hi: 'कम से कम 2 अक्षर दर्ज करें',
      );

  String get errEmailRequired => _pick(
        en: 'Email address is required',
        mr: 'ईमेल पत्ता आवश्यक आहे',
        hi: 'ईमेल पता आवश्यक है',
      );

  String get errEmailInvalid => _pick(
        en: 'Enter a valid email address',
        mr: 'वैध ईमेल पत्ता टाका',
        hi: 'मान्य ईमेल पता दर्ज करें',
      );

  String get errMobileRequired => _pick(
        en: 'Mobile number is required',
        mr: 'मोबाइल क्रमांक आवश्यक आहे',
        hi: 'मोबाइल नंबर आवश्यक है',
      );

  String get errMobileInvalid => _pick(
        en: 'Enter a valid 10 to 15 digit mobile number',
        mr: '10 ते 15 अंकी वैध मोबाइल क्रमांक टाका',
        hi: '10 से 15 अंकों का मान्य मोबाइल नंबर दर्ज करें',
      );

  String get errPasswordRequired => _pick(
        en: 'Password is required',
        mr: 'पासवर्ड आवश्यक आहे',
        hi: 'पासवर्ड आवश्यक है',
      );

  String get errPasswordMinLength => _pick(
        en: 'Password must be at least 8 characters',
        mr: 'पासवर्ड किमान 8 अक्षरांचा असावा',
        hi: 'पासवर्ड कम से कम 8 अक्षरों का होना चाहिए',
      );

  String get errConfirmPasswordRequired => _pick(
        en: 'Please confirm your password',
        mr: 'कृपया पासवर्डची पुष्टी करा',
        hi: 'कृपया अपने पासवर्ड की पुष्टि करें',
      );

  String get errPasswordMismatch => _pick(
        en: 'Passwords do not match',
        mr: 'दोन्ही पासवर्ड जुळत नाहीत',
        hi: 'दोनों पासवर्ड मेल नहीं खाते',
      );

  String get errTermsRequired => _pick(
        en: 'Accept the Terms & Conditions and Privacy Policy to continue',
        mr: 'पुढे जाण्यासाठी नियम व अटी आणि गोपनीयता धोरण मान्य करा',
        hi: 'आगे बढ़ने के लिए नियम, शर्तें और गोपनीयता नीति स्वीकार करें',
      );

  String get errCodeRequired => _pick(
        en: 'Verification code is required',
        mr: 'पडताळणी कोड आवश्यक आहे',
        hi: 'सत्यापन कोड आवश्यक है',
      );

  String get errCodeInvalid => _pick(
        en: 'Enter the complete verification code from your email',
        mr: 'ईमेलमधील पूर्ण पडताळणी कोड टाका',
        hi: 'अपने ईमेल का पूरा सत्यापन कोड दर्ज करें',
      );

  // Common & Errors
  String get errNetwork => _pick(
        en: 'Unable to connect to the server. Check your connection and try again.',
        mr: 'सर्व्हरशी संपर्क होऊ शकला नाही. इंटरनेट तपासा आणि पुन्हा प्रयत्न करा.',
        hi: 'सर्वर से संपर्क नहीं हो सका। अपना कनेक्शन जांचें और पुनः प्रयास करें।',
      );

  String get errTimeout => _pick(
        en: 'Request timed out. Please try again.',
        mr: 'विनंतीला खूप वेळ लागला. कृपया पुन्हा प्रयत्न करा.',
        hi: 'अनुरोध में समय समाप्त हो गया। कृपया पुनः प्रयास करें।',
      );

  String get errUnexpected => _pick(
        en: 'Something went wrong. Please try again.',
        mr: 'काहीतरी चूक झाली. कृपया पुन्हा प्रयत्न करा.',
        hi: 'कुछ गलत हो गया। कृपया पुनः प्रयास करें।',
      );

  String get closeLabel => _pick(en: 'Close', mr: 'बंद करा', hi: 'बंद करें');
  String get backLabel => _pick(en: 'Back', mr: 'मागे', hi: 'वापस');
  String get languageLabel => _pick(en: 'Language', mr: 'भाषा', hi: 'भाषा');
  String get themeLabel => _pick(en: 'Theme', mr: 'थीम', hi: 'थीम');
  String get themeSystem => _pick(en: 'System', mr: 'सिस्टम', hi: 'सिस्टम');
  String get themeLight => _pick(en: 'Light', mr: 'लाइट', hi: 'लाइट');
  String get themeDark => _pick(en: 'Dark', mr: 'डार्क', hi: 'डार्क');
  String get signOut => _pick(en: 'Sign out', mr: 'बाहेर पडा', hi: 'साइन आउट');

  // Status labels
  String get statusPending => _pick(en: 'Pending', mr: 'प्रलंबित', hi: 'लंबित');
  String get statusReceived =>
      _pick(en: 'Received', mr: 'नोंदवली', hi: 'दर्ज हुई');
  String get statusAssigned => _pick(en: 'Assigned', mr: 'नेमलेले', hi: 'सौंपा गया');
  String get statusInProgress =>
      _pick(en: 'In progress', mr: 'काम सुरू आहे', hi: 'प्रगति पर');
  String get statusResolved =>
      _pick(en: 'Resolved', mr: 'सोडवले', hi: 'समाधान हुआ');
  String get statusClosed => _pick(en: 'Closed', mr: 'बंद केले', hi: 'बंद किया गया');
  String get statusReopened =>
      _pick(en: 'Reopened', mr: 'पुन्हा उघडली', hi: 'पुनः खोली गई');
  String get statusSevere => _pick(en: 'Severe', mr: 'गंभीर', hi: 'गंभीर');

  // Urgency labels
  String get urgencyLow => _pick(en: 'Low', mr: 'कमी', hi: 'कम');
  String get urgencyMedium => _pick(en: 'Medium', mr: 'मध्यम', hi: 'मध्यम');
  String get urgencyHigh => _pick(en: 'High', mr: 'तातडीची', hi: 'उच्च');
  String get urgencyCritical =>
      _pick(en: 'Critical', mr: 'अत्यंत गंभीर', hi: 'अत्यंत गंभीर');

  // Common Phase 2 Actions & States
  String get retryLabel => _pick(en: 'Retry', mr: 'पुन्हा प्रयत्न करा', hi: 'पुनः प्रयास करें');
  String get saveChanges => _pick(en: 'Save changes', mr: 'बदल जतन करा', hi: 'बदलाव सहेजें');
  String get cancelLabel => _pick(en: 'Cancel', mr: 'रद्द करा', hi: 'रद्द करें');
  String get confirmLabel => _pick(en: 'Confirm', mr: 'पुष्टी करा', hi: 'पुष्टि करें');
  String get notificationsTitle =>
      _pick(en: 'Notifications', mr: 'सूचना', hi: 'सूचनाएं');
  String get markAllRead =>
      _pick(en: 'Mark all read', mr: 'सर्व वाचले', hi: 'सभी पढ़े गए');
  String get noNotifications =>
      _pick(en: 'No new notifications right now', mr: 'सध्या कोणत्याही नवीन सूचना नाहीत', hi: 'अभी कोई नई सूचना नहीं है');

  // Voice Chat & Intake
  String get chatGreeting => _pick(
        en: 'Namaskar. Tell me your civic problem by voice or text in Marathi, Hindi, or English.',
        mr: 'नमस्कार. तुमची नागरी समस्या मराठी, हिंदी किंवा इंग्रजीत बोलून किंवा लिहून सांगा.',
        hi: 'नमस्कार। अपनी नागरिक समस्या मराठी, हिंदी या अंग्रेज़ी में बोलकर या लिखकर बताएं।',
      );
  String get chatSubtitle => _pick(
        en: 'AI Civic Intake Assistant',
        mr: 'AI नागरी तक्रार सहाय्यक',
        hi: 'AI नागरिक शिकायत सहायक',
      );
  String get chatHint => _pick(
        en: 'Type or speak your complaint...',
        mr: 'तक्रार लिहा किंवा बोला...',
        hi: 'शिकायत लिखें या बोलें...',
      );
  String get recordingListening => _pick(
        en: 'Listening... tap send when done',
        mr: 'ऐकत आहे... पूर्ण झाल्यावर पाठवा दाबा',
        hi: 'सुन रहे हैं... पूरा होने पर भेजें दबाएं',
      );
  String get micUnavailableHint => _pick(
        en: 'Microphone unavailable on this device. Please type your complaint or upload a file.',
        mr: 'या डिव्हाइसवर माइक उपलब्ध नाही. कृपया तक्रार टाइप करा.',
        hi: 'इस डिवाइस पर माइक्रोफ़ोन उपलब्ध नहीं है। कृपया अपनी शिकायत टाइप करें।',
      );
  String get readAloudTooltip => _pick(
        en: 'Read aloud',
        mr: 'वाचून दाखवा',
        hi: 'पढ़कर सुनाएं',
      );
  String get viewTranscript => _pick(
        en: 'Transcript',
        mr: 'मजकूर पहा',
        hi: 'लिखित रूप',
      );
  String get sendMessageTooltip => _pick(
        en: 'Send message',
        mr: 'संदेश पाठवा',
        hi: 'संदेश भेजें',
      );
  String get startRecordingTooltip => _pick(
        en: 'Record voice complaint',
        mr: 'आवाज रेकॉर्ड करा',
        hi: 'आवाज़ रिकॉर्ड करें',
      );
  String get cancelRecordingTooltip => _pick(
        en: 'Cancel recording',
        mr: 'रेकॉर्डिंग रद्द करा',
        hi: 'रिकॉर्डिंग रद्द करें',
      );
  String get attachPhotoTooltip => _pick(
        en: 'Attach evidence photo',
        mr: 'पुरावा फोटो जोडा',
        hi: 'प्रमाण फ़ोटो जोड़ें',
      );
  String get aiDraftBadge => _pick(
        en: 'AI-generated draft · Please verify',
        mr: 'AI-निर्मित मसुदा · कृपया तपासा',
        hi: 'AI द्वारा तैयार ड्राफ्ट · कृपया जांचें',
      );
  String get aiConfidenceLabel => _pick(
        en: 'AI confidence',
        mr: 'AI विश्वास गुण',
        hi: 'AI विश्वास स्कोर',
      );
  String get draftLabel => _pick(en: 'DRAFT', mr: 'मसुदा', hi: 'ड्राफ्ट');
  String get notSubmittedYet => _pick(
        en: 'Not submitted yet',
        mr: 'अजून नोंदवलेली नाही',
        hi: 'अभी दर्ज नहीं हुई',
      );
  String get categoryField => _pick(en: 'Category', mr: 'प्रकार', hi: 'श्रेणी');
  String get locationField => _pick(en: 'Location', mr: 'ठिकाण', hi: 'स्थान');
  String get urgencyField => _pick(en: 'Urgency', mr: 'तातडी', hi: 'तात्कालिकता');
  String get descriptionField =>
      _pick(en: 'Description', mr: 'वर्णन', hi: 'विवरण');
  String get wardField => _pick(
        en: 'Ward / landmark (optional)',
        mr: 'प्रभाग / खूण (ऐच्छिक)',
        hi: 'वार्ड / लैंडमार्क (वैकल्पिक)',
      );
  String get missingDetailsField => _pick(
        en: 'Missing details',
        mr: 'अपूर्ण माहिती',
        hi: 'अधूरी जानकारी',
      );
  String get photosField => _pick(en: 'Photos', mr: 'फोटो', hi: 'फ़ोटो');
  String get addPhotoLabel =>
      _pick(en: 'Add photo', mr: 'फोटो जोडा', hi: 'फ़ोटो जोड़ें');
  String get readMore => _pick(en: 'Read more', mr: 'अधिक वाचा', hi: 'और पढ़ें');
  String get showLess => _pick(en: 'Show less', mr: 'कमी दाखवा', hi: 'कम दिखाएं');
  String get bilingualOriginal =>
      _pick(en: 'Original', mr: 'मूळ भाषा', hi: 'मूल भाषा');
  String get bilingualEnglish =>
      _pick(en: 'English', mr: 'इंग्रजी', hi: 'अंग्रेज़ी');
  String get confirmSubmitDraft => _pick(
        en: 'Confirm & Submit',
        mr: 'पुष्टी करा व नोंदवा',
        hi: 'पुष्टि करें और दर्ज करें',
      );
  String get editModifyDraft => _pick(
        en: 'Edit / Modify Draft',
        mr: 'मसुद्यात बदल करा',
        hi: 'ड्राफ्ट संशोधित करें',
      );
  String get cancelDraft => _pick(
        en: 'Cancel Draft',
        mr: 'मसुदा रद्द करा',
        hi: 'ड्राफ्ट रद्द करें',
      );
  String get confirmDraftSheetTitle => _pick(
        en: 'Submit this grievance?',
        mr: 'ही तक्रार नोंदवायची का?',
        hi: 'क्या यह शिकायत दर्ज करें?',
      );
  String get confirmDraftSheetBody => _pick(
        en: 'Only after your confirmation will this draft become an official GRV ticket routed to the responsible department.',
        mr: 'तुमच्या पुष्टीनंतरच या मसुद्याचे अधिकृत GRV तिकीटात रूपांतर होईल.',
        hi: 'आपकी पुष्टि के बाद ही यह ड्राफ्ट आधिकारिक GRV टिकट बनेगा।',
      );
  String get cancelDraftSheetTitle => _pick(
        en: 'Cancel this draft?',
        mr: 'हा मसुदा रद्द करायचा का?',
        hi: 'क्या यह ड्राफ्ट रद्द करें?',
      );
  String get cancelDraftSheetBody => _pick(
        en: 'The draft will be marked cancelled in the audit log. You can start a new complaint anytime.',
        mr: 'हा मसुदा रद्द म्हणून नोंदवला जाईल. तुम्ही कधीही नवीन तक्रार सुरू करू शकता.',
        hi: 'यह ड्राफ्ट रद्द के रूप में दर्ज होगा। आप कभी भी नई शिकायत शुरू कर सकते हैं।',
      );
  String get draftCancelledMessage => _pick(
        en: 'Draft cancelled. Start a new complaint anytime.',
        mr: 'मसुदा रद्द केला आहे. तुम्ही कधीही नवीन तक्रार सुरू करू शकता.',
        hi: 'ड्राफ्ट रद्द किया गया। आप कभी भी नई शिकायत शुरू कर सकते हैं।',
      );
  String get ticketCreatedTitle => _pick(
        en: 'Grievance submitted',
        mr: 'तक्रार यशस्वीरित्या नोंदवली',
        hi: 'शिकायत दर्ज हो गई',
      );
  String get viewComplaintDetails => _pick(
        en: 'View Complaint Details',
        mr: 'तक्रारीचा तपशील पहा',
        hi: 'शिकायत का विवरण देखें',
      );
  String get startNewComplaint => _pick(
        en: 'New Complaint',
        mr: 'नवीन तक्रार',
        hi: 'नई शिकायत',
      );
  String get sensitiveNotice => _pick(
        en: 'Identity protection applies. Sensitive cases are handled strictly by authorized human officers.',
        mr: 'ओळख संरक्षण लागू आहे. संवेदनशील प्रकरणे केवळ अधिकृत अधिकारीच हाताळतात.',
        hi: 'पहचान सुरक्षा लागू है। संवेदनशील मामले केवल अधिकृत अधिकारियों द्वारा देखे जाते हैं।',
      );
  String get queuedOfflineNote => _pick(
        en: 'Offline — queued to retry when connected',
        mr: 'ऑफलाइन — इंटरनेट आल्यावर पुन्हा प्रयत्न करा',
        hi: 'ऑफ़लाइन — कनेक्शन आने पर पुनः प्रयास करें',
      );

  // Modify Draft Screen
  String get modifyDraftTitle => _pick(
        en: 'Modify Draft',
        mr: 'मसुदा बदला',
        hi: 'ड्राफ्ट संशोधित करें',
      );
  String get modifyViaChat => _pick(
        en: 'Chat (Voice/Text)',
        mr: 'चॅट (आवाज/मजकूर)',
        hi: 'चैट (आवाज़/टेक्स्ट)',
      );
  String get editManually => _pick(
        en: 'Edit Manually',
        mr: 'स्वतः संपादित करा',
        hi: 'मैन्युअल संपादन',
      );
  String get modifyChatPrompt => _pick(
        en: 'What would you like to change? (e.g., update location or change urgency)',
        mr: 'काय बदल करायचे आहे? (उदा. ठिकाण बदला किंवा तातडी बदला)',
        hi: 'आपको क्या बदलना है? (जैसे स्थान या तात्कालिकता बदलें)',
      );
  String get modifyInstructionHint => _pick(
        en: 'Describe your change...',
        mr: 'तुमचा बदल लिहा किंवा बोला...',
        hi: 'अपना बदलाव लिखें या बोलें...',
      );
  String get changedBadge => _pick(en: 'Changed', mr: 'बदलले', hi: 'बदला गया');
  String get aiPolishButton => _pick(
        en: 'AI Polish',
        mr: 'AI मजकूर सुधारा',
        hi: 'AI भाषा सुधारें',
      );
  String get polishCompareTitle => _pick(
        en: 'Compare wording',
        mr: 'मजकूर तुलना',
        hi: 'लेख की तुलना करें',
      );
  String get polishYours => _pick(en: 'Yours', mr: 'तुमचा मजकूर', hi: 'आपका लेख');
  String get polishImproved =>
      _pick(en: 'Improved', mr: 'सुधारलेला', hi: 'सुधारा गया');
  String get polishSameFactsNote => _pick(
        en: 'Improves grammar and clarity while keeping your exact facts.',
        mr: 'तुमचीच माहिती कायम ठेवून भाषा अधिक स्पष्ट केली आहे.',
        hi: 'आपके तथ्यों को बिना बदले भाषा और स्पष्ट की गई है।',
      );
  String get useImproved => _pick(
        en: 'Use improved',
        mr: 'सुधारलेला वापरा',
        hi: 'सुधारा हुआ उपयोग करें',
      );
  String get keepMine =>
      _pick(en: 'Keep mine', mr: 'माझाच ठेवा', hi: 'मेरा ही रखें');
  String get addEvidenceSection => _pick(
        en: 'Add Evidence & Manage Photos',
        mr: 'पुरावे जोडा व फोटो व्यवस्थापित करा',
        hi: 'प्रमाण जोड़ें और फ़ोटो प्रबंधित करें',
      );
  String get cameraSource => _pick(en: 'Camera', mr: 'कॅमेरा', hi: 'कैमरा');
  String get gallerySource => _pick(en: 'Gallery', mr: 'गॅलरी', hi: 'गैलरी');
  String get sampleEvidenceSource =>
      _pick(en: 'Civic Sample', mr: 'नमुना फोटो', hi: 'उदाहरण फ़ोटो');
  String get gpsSource => _pick(en: 'GPS Pin', mr: 'GPS ठिकाण', hi: 'GPS स्थान');
  String get pickSampleTitle => _pick(
        en: 'Attach civic sample photo',
        mr: 'नमुना नागरी फोटो निवडा',
        hi: 'नागरिक उदाहरण फ़ोटो चुनें',
      );
  String get imageCrop => _pick(en: 'Crop', mr: 'क्रॉप', hi: 'क्रॉप');
  String get imageEnhance => _pick(en: 'Enhance', mr: 'सुधारा', hi: 'सुधार');
  String get imageRotate => _pick(en: 'Rotate', mr: 'फिरवा', hi: 'घुमाएं');
  String get imageCompress => _pick(en: 'Compress', mr: 'लहान करा', hi: 'संपीड़ित');
  String get imageRemove => _pick(en: 'Remove', mr: 'काढा', hi: 'हटाएं');
  String get exifStrippedNote => _pick(
        en: 'EXIF location stripped · compressed under 5 MB',
        mr: 'सुरक्षिततेसाठी EXIF माहिती काढली · 5 MB पेक्षा कमी',
        hi: 'सुरक्षा के लिए EXIF जानकारी हटाई गई · 5 MB से कम',
      );
  String get modifiedFieldsTitle => _pick(
        en: 'Modified Fields',
        mr: 'बदललेले रकाने',
        hi: 'बदले गए फ़ील्ड',
      );
  String get draftVersionHistoryTitle => _pick(
        en: 'Draft Version History',
        mr: 'मसुदा आवृत्ती इतिहास',
        hi: 'ड्राफ्ट संस्करण इतिहास',
      );
  String get confirmUpdateButton => _pick(
        en: 'Confirm Update',
        mr: 'बदल निश्चित करा',
        hi: 'अपडेट की पुष्टि करें',
      );
  String get continueEditingButton => _pick(
        en: 'Continue Editing',
        mr: 'संपादन सुरू ठेवा',
        hi: 'संपादन जारी रखें',
      );
  String get useGpsTooltip => _pick(
        en: 'Use current GPS location',
        mr: 'सध्याचे GPS ठिकाण वापरा',
        hi: 'वर्तमान GPS स्थान उपयोग करें',
      );

  // Dashboard
  String greetingForHour(int hour, String name) {
    final cleanName = name.trim().isEmpty ? '' : ', ${name.trim()}';
    if (hour < 12) {
      return _pick(
        en: 'Good morning$cleanName',
        mr: 'शुभ प्रभात$cleanName',
        hi: 'सुप्रभात$cleanName',
      );
    }
    if (hour < 17) {
      return _pick(
        en: 'Good afternoon$cleanName',
        mr: 'नमस्कार$cleanName',
        hi: 'नमस्कार$cleanName',
      );
    }
    return _pick(
      en: 'Good evening$cleanName',
      mr: 'शुभ संध्या$cleanName',
      hi: 'शुभ संध्या$cleanName',
    );
  }

  String get totalComplaints => _pick(
        en: 'Total complaints',
        mr: 'एकूण तक्रारी',
        hi: 'कुल शिकायतें',
      );
  String get last7DaysLabel => _pick(
        en: 'Last 7 days',
        mr: 'मागील 7 दिवस',
        hi: 'पिछले 7 दिन',
      );
  String get newComplaintAction => _pick(
        en: 'New Complaint',
        mr: 'नवीन तक्रार',
        hi: 'नई शिकायत',
      );
  String get complaintsByCategory => _pick(
        en: 'Complaints by category',
        mr: 'प्रकारानुसार तक्रारी',
        hi: 'श्रेणी के अनुसार शिकायतें',
      );
  String get recentComplaints => _pick(
        en: 'Recent Complaints',
        mr: 'अलीकडील तक्रारी',
        hi: 'हाल की शिकायतें',
      );
  String get filterAll => _pick(en: 'All', mr: 'सर्व', hi: 'सभी');
  String get noComplaintsYet => _pick(
        en: 'No grievances reported yet',
        mr: 'अजून कोणतीही तक्रार नोंदवलेली नाही',
        hi: 'अभी तक कोई शिकायत दर्ज नहीं है',
      );
  String get startComplaintCta => _pick(
        en: 'File New Report',
        mr: 'नवीन तक्रार नोंदवा',
        hi: 'नई शिकायत दर्ज करें',
      );

  String get dashboardSubtitle => _pick(
        en: 'Track and manage your reports easily',
        mr: 'तुमच्या तक्रारी सहज पहा आणि व्यवस्थापित करा',
        hi: 'अपनी शिकायतें आसानी से देखें और प्रबंधित करें',
      );

  String get reportsFiledLabel => _pick(
        en: 'Reports Filed',
        mr: 'नोंदवलेल्या',
        hi: 'दर्ज शिकायतें',
      );

  String get underReviewLabel => _pick(
        en: 'Under Review',
        mr: 'तपासणीखाली',
        hi: 'समीक्षाधीन',
      );

  String get fileNewReportTitle => _pick(
        en: 'File New Report',
        mr: 'नवीन तक्रार नोंदवा',
        hi: 'नई शिकायत दर्ज करें',
      );

  String get fileNewReportSubtitle => _pick(
        en: 'Report instantly by voice or text',
        mr: 'आवाज किंवा मजकुराद्वारे त्वरित नोंदवा',
        hi: 'आवाज़ या टेक्स्ट से तुरंत दर्ज करें',
      );

  String get trackExistingReportsTitle => _pick(
        en: 'Track Existing Reports',
        mr: 'तक्रारीची स्थिती पहा',
        hi: 'शिकायत की स्थिति देखें',
      );

  String get trackExistingReportsSubtitle => _pick(
        en: 'Check status & updates',
        mr: 'सद्यस्थिती व अपडेट्स तपासा',
        hi: 'स्थिति और अपडेट जांचें',
      );

  String get discoverAndLearn => _pick(
        en: 'Discover & Learn',
        mr: 'माहिती आणि मार्गदर्शन',
        hi: 'जानें और सीखें',
      );

  String get viewAllLabel => _pick(
        en: 'View All',
        mr: 'सर्व पहा',
        hi: 'सभी देखें',
      );

  String get myReportsTitle => _pick(
        en: 'My Reports',
        mr: 'माझ्या तक्रारी',
        hi: 'मेरी शिकायतें',
      );

  String get learnDraftTitle => _pick(
        en: 'Draft Reports',
        mr: 'मसुदा तक्रार',
        hi: 'ड्राफ्ट शिकायत',
      );

  String get learnDraftSubtitle => _pick(
        en: 'Verify AI drafts',
        mr: 'मसुदा तपासा',
        hi: 'ड्राफ्ट जांचें',
      );

  String get learnDraftBody => _pick(
        en: 'Every voice or text message creates a versioned draft (DRF). Only after you review category, location, and urgency and tap Confirm will an official ticket be routed to the municipal department.',
        mr: 'प्रत्येक आवाज किंवा मजकूर संदेशातून आवृत्तीबद्ध मसुदा (DRF) तयार होतो. तुम्ही प्रकार, ठिकाण आणि तातडी तपासून पुष्टी केल्यावरच अधिकृत तक्रार संबंधित विभागाकडे पाठवली जाते.',
        hi: 'हर आवाज़ या टेक्स्ट संदेश से एक संस्करणयुक्त ड्राफ्ट (DRF) बनता है। श्रेणी, स्थान और तात्कालिकता जांचकर पुष्टि करने के बाद ही आधिकारिक टिकट विभाग को भेजा जाता है।',
      );

  String get learnVoiceTitle => _pick(
        en: 'Information Reporting',
        mr: 'माहिती नोंदणी',
        hi: 'सूचना रिपोर्टिंग',
      );

  String get learnVoiceSubtitle => _pick(
        en: 'Photo & landmark',
        mr: 'फोटो व खूण',
        hi: 'फ़ोटो और पता',
      );

  String get learnVoiceBody => _pick(
        en: 'Mention the ward or nearest landmark and attach a compressed photo. EXIF location metadata is automatically stripped for citizen privacy before upload.',
        mr: 'तक्रार सांगताना प्रभाग किंवा जवळची खूण स्पष्ट सांगा आणि फोटो जोडा. अपलोडपूर्वी नागरिकांच्या गोपनीयतेसाठी फोटोतील EXIF माहिती आपोआप काढली जाते.',
        hi: 'शिकायत बताते समय वार्ड या नज़दीकी पहचान का उल्लेख करें और फ़ोटो जोड़ें। अपलोड से पहले गोपनीयता के लिए EXIF डेटा स्वतः हटा दिया जाता है।',
      );

  String get learnSlaTitle => _pick(
        en: 'Grievance Guidelines',
        mr: 'नियम व मुदत',
        hi: 'दिशानिर्देश',
      );

  String get learnSlaSubtitle => _pick(
        en: 'Know your rights',
        mr: 'तुमचे हक्क व नियम',
        hi: 'अधिकार व समयसीमा',
      );

  String get learnSlaBody => _pick(
        en: 'Each department tracks a target resolution deadline. Once resolved, you can confirm closure or dispute to reopen for human officer inspection.',
        mr: 'प्रत्येक विभागासाठी ठरलेली निराकरण मुदत असते. काम पूर्ण झाल्यावर तुम्ही त्याची पुष्टी करू शकता किंवा काम अपूर्ण असल्यास आक्षेप नोंदवून तक्रार पुन्हा उघडू शकता.',
        hi: 'प्रत्येक विभाग के पास समाधान की लक्ष्य समयसीमा होती है। कार्य पूरा होने पर आप पुष्टि कर सकते हैं या असंतुष्ट होने पर आपत्ति दर्ज कर पुनः खोल सकते हैं।',
      );

  String get voiceEmptyPrompt => _pick(
        en: 'Tap the mic and describe the problem',
        mr: 'माइक दाबा आणि समस्या सांगा',
        hi: 'माइक दबाएं और समस्या बताएं',
      );

  // Profile
  String get editProfile => _pick(
        en: 'Edit Profile',
        mr: 'प्रोफाइल बदला',
        hi: 'प्रोफ़ाइल संपादित करें',
      );
  String get segmentInfo => _pick(en: 'Info', mr: 'माहिती', hi: 'जानकारी');
  String get segmentHistory => _pick(en: 'History', mr: 'इतिहास', hi: 'इतिहास');
  String get segmentUpdates => _pick(en: 'Updates', mr: 'अपडेट्स', hi: 'अपडेट');
  String get personalInfoTitle => _pick(
        en: 'Citizen details',
        mr: 'नागरिक माहिती',
        hi: 'नागरिक विवरण',
      );
  String get pseudonymLabel => _pick(
        en: 'Protected ID',
        mr: 'संरक्षित ओळख',
        hi: 'संरक्षित आईडी',
      );
  String get accountSecurityTitle => _pick(
        en: 'Email & Security',
        mr: 'ईमेल व सुरक्षा',
        hi: 'ईमेल और सुरक्षा',
      );
  String get changeEmailActionTitle => _pick(
        en: 'Change Email',
        mr: 'ईमेल बदला',
        hi: 'ईमेल बदलें',
      );
  String get changeEmailSubtitle => _pick(
        en: 'Verify current password and receive confirmation via email',
        mr: 'सध्याचा पासवर्ड तपासा व ईमेलवर पुष्टीकरण मिळवा',
        hi: 'वर्तमान पासवर्ड जांचें और ईमेल द्वारा पुष्टि पाएं',
      );
  String get resetPasswordViaEmail => _pick(
        en: 'Reset Password via Email',
        mr: 'ईमेलद्वारे पासवर्ड बदला',
        hi: 'ईमेल से पासवर्ड रीसेट करें',
      );
  String get resetPasswordSubtitle => _pick(
        en: 'Send a 6-digit verification token to your email',
        mr: 'तुमच्या ईमेलवर 6-अंकी पडताळणी कोड पाठवा',
        hi: 'अपने ईमेल पर 6-अंकों का सत्यापन कोड भेजें',
      );
  String get currentPasswordLabel => _pick(
        en: 'Current password',
        mr: 'सध्याचा पासवर्ड',
        hi: 'वर्तमान पासवर्ड',
      );
  String get newEmailLabel => _pick(
        en: 'New email address',
        mr: 'नवीन ईमेल पत्ता',
        hi: 'नया ईमेल पता',
      );
  String get emailUpdatedSuccess => _pick(
        en: 'Email updated and notification sent via Brevo',
        mr: 'ईमेल अपडेट झाला आणि सूचना पाठवली आहे',
        hi: 'ईमेल अपडेट हो गया और सूचना भेज दी गई है',
      );
  String get searchHistoryHint => _pick(
        en: 'Search complaints by ID or location',
        mr: 'ID किंवा ठिकाणाने तक्रार शोधा',
        hi: 'ID या स्थान से शिकायत खोजें',
      );
  String get notificationChannelsTitle => _pick(
        en: 'Notification channels',
        mr: 'सूचना माध्यमे',
        hi: 'सूचना माध्यम',
      );
  String get pushAlerts => _pick(en: 'In-app & Push', mr: 'अॅप अलर्ट', hi: 'ऐप अलर्ट');
  String get emailAlerts => _pick(en: 'Email updates', mr: 'ईमेल अपडेट्स', hi: 'ईमेल अपडेट');
  String get whatsappAlerts => _pick(en: 'WhatsApp updates', mr: 'WhatsApp अपडेट्स', hi: 'WhatsApp अपडेट');

  // Complaint Detail & Dispute
  String get complaintDetailsTitle => _pick(
        en: 'Complaint Details',
        mr: 'तक्रार तपशील',
        hi: 'शिकायत विवरण',
      );
  String get departmentLabel => _pick(en: 'Department', mr: 'विभाग', hi: 'विभाग');
  String get slaDeadlineLabel => _pick(
        en: 'Target SLA',
        mr: 'अपेक्षित मुदत',
        hi: 'लक्ष्य समयसीमा',
      );
  String get statusStepperTitle => _pick(
        en: 'Resolution Progress',
        mr: 'निराकरण प्रगती',
        hi: 'समाधान प्रगति',
      );
  String get stageReported => _pick(en: 'Reported', mr: 'नोंदवली', hi: 'दर्ज');
  String get stageScreened =>
      _pick(en: 'Policy Screened', mr: 'धोरण तपासणी', hi: 'नीति जांच');
  String get stageAssigned => _pick(en: 'Assigned', mr: 'नेमलेली', hi: 'सौंपी गई');
  String get stageInProgress =>
      _pick(en: 'In Progress', mr: 'काम सुरू', hi: 'प्रगति पर');
  String get stageResolved => _pick(en: 'Resolved', mr: 'सोडवली', hi: 'सुलझी');
  String get stageClosed => _pick(en: 'Closed', mr: 'बंद', hi: 'बंद');
  String get evidencePhotosTitle => _pick(
        en: 'Evidence & Work Photos',
        mr: 'पुरावा व कामाचे फोटो',
        hi: 'प्रमाण और कार्य फ़ोटो',
      );
  String get beforeLabel => _pick(en: 'Before', mr: 'पूर्वी', hi: 'पहले');
  String get afterWorkLabel => _pick(en: 'After Work', mr: 'कामानंतर', hi: 'कार्य के बाद');
  String get auditTimelineTitle => _pick(
        en: 'Audit Timeline',
        mr: 'ऑडिट वेळरेषा',
        hi: 'ऑडिट समयरेखा',
      );
  String get actorAiLabel => _pick(en: 'AI_SYSTEM', mr: 'AI_SYSTEM', hi: 'AI_SYSTEM');
  String get actorHumanLabel => _pick(en: 'HUMAN', mr: 'अधिकारी', hi: 'अधिकारी');
  String get actorDepartmentLabel =>
      _pick(en: 'DEPARTMENT', mr: 'विभाग', hi: 'विभाग');
  String get actorCitizenLabel => _pick(en: 'CITIZEN', mr: 'तुम्ही', hi: 'आप');
  String get aiSummaryUnverified => _pick(
        en: 'AI summary · unverified',
        mr: 'AI सारांश · असत्यापित',
        hi: 'AI सारांश · असत्यापित',
      );
  String get resolutionCheckTitle => _pick(
        en: 'Confirm or Dispute Resolution',
        mr: 'निराकरणाची पुष्टी किंवा आक्षेप',
        hi: 'समाधान की पुष्टि या आपत्ति',
      );
  String get confirmResolutionButton => _pick(
        en: 'Confirm Resolution',
        mr: 'निराकरण मान्य करा',
        hi: 'समाधान की पुष्टि करें',
      );
  String get disputeResolutionButton => _pick(
        en: 'Dispute Resolution',
        mr: 'आक्षेप नोंदवा',
        hi: 'समाधान पर आपत्ति करें',
      );
  String get disputeModalTitle => _pick(
        en: 'Dispute & Reopen Grievance',
        mr: 'आक्षेप नोंदवा व पुन्हा उघडा',
        hi: 'आपत्ति दर्ज करें और पुनः खोलें',
      );
  String get disputeModalSubtitle => _pick(
        en: 'Disputing automatically reopens this ticket and escalates it for human officer verification.',
        mr: 'आक्षेप नोंदवल्यास तक्रार आपोआप पुन्हा उघडली जाते आणि वरिष्ठ अधिकारी तपासणी करतात.',
        hi: 'आपत्ति करने पर शिकायत स्वतः पुनः खुल जाती है और अधिकारी समीक्षा करते हैं।',
      );
  String get disputeReasonLabel => _pick(
        en: 'Reason for dispute',
        mr: 'आक्षेपाचे कारण',
        hi: 'आपत्ति का कारण',
      );
  String get disputeReasonHint => _pick(
        en: 'Describe what remains unresolved...',
        mr: 'अजून कोणती समस्या बाकी आहे ते लिहा...',
        hi: 'बताएं कि क्या समस्या अभी बाकी है...',
      );
  String get disputeSubmitButton => _pick(
        en: 'Submit Dispute & Reopen',
        mr: 'आक्षेप नोंदवून पुन्हा उघडा',
        hi: 'आपत्ति दर्ज करें और पुनः खोलें',
      );
  String get resolutionConfirmedBanner => _pick(
        en: 'Thank you. Ticket closed after your confirmation.',
        mr: 'धन्यवाद. तुमच्या पुष्टीनंतर तक्रार बंद केली आहे.',
        hi: 'धन्यवाद। आपकी पुष्टि के बाद शिकायत बंद कर दी गई है।',
      );
  String get ticketReopenedBanner => _pick(
        en: 'Ticket reopened for human inspection.',
        mr: 'तक्रार मानवी तपासणीसाठी पुन्हा उघडली आहे.',
        hi: 'शिकायत अधिकारी निरीक्षण के लिए पुनः खोली गई है।',
      );

  // Shell preview (Phase 1 placeholder for /app)
  String get citizenSessionReady => _pick(
        en: 'Authenticated session active',
        mr: 'प्रमाणीकृत सत्र सक्रिय आहे',
        hi: 'प्रमाणित सत्र सक्रिय है',
      );

  String get phase1ShellSubtitle => _pick(
        en: 'Voice Chat, Dashboard, and Profile tabs connect here.',
        mr: 'येथे व्हॉइस चॅट, डॅशबोर्ड आणि प्रोफाइल टॅब जोडले जातील.',
        hi: 'यहां वॉइस चैट, डैशबोर्ड और प्रोफ़ाइल टैब जुड़ेंगे।',
      );

  // Live Multilingual Voice Input, Analysis & Spoken TTS
  String get speechLangAuto => _pick(en: 'Auto', mr: 'स्वयं', hi: 'ऑटो');
  String get speechLangEn => 'EN';
  String get speechLangHi => 'हिंदी';
  String get speechLangMr => 'मराठी';

  String get listeningLiveLabel => _pick(
        en: 'Listening live in English, Hindi & Marathi...',
        mr: 'थेट ऐकत आहे (मराठी / हिंदी / English)...',
        hi: 'लाइव सुन रहा है (हिंदी / मराठी / English)...',
      );

  String get aiVoiceAssistantLabel => _pick(
        en: 'AI Voice Assistant',
        mr: 'AI आवाज सहाय्यक',
        hi: 'AI वॉइस असिस्टेंट',
      );

  String get agentPlanningRunningTitle => _pick(
        en: 'AI Agents are analyzing...',
        mr: 'AI एजंट विश्लेषण करत आहेत...',
        hi: 'AI एजेंट विश्लेषण कर रहे हैं...',
      );

  String get agentPlanningDoneTitle => _pick(
        en: 'AI Multi-Agent Analysis',
        mr: 'AI बहु-एजंट विश्लेषण',
        hi: 'AI बहु-एजेंट विश्लेषण',
      );

  String get agentStepIntakeTitle => _pick(
        en: 'Understand speech & extract facts',
        mr: 'आवाज समजून मुख्य माहिती काढणे',
        hi: 'आवाज़ समझना और मुख्य तथ्य निकालना',
      );

  String get agentStepPolicyTitle => _pick(
        en: 'Verify civic policy & safety rules',
        mr: 'धोरण व सुरक्षितता तपासणी',
        hi: 'नीति और सुरक्षा नियम जांचना',
      );

  String get agentStepVectorTitle => _pick(
        en: 'Search civic categories & duplicates',
        mr: 'संबंधित विभाग व नक्कल शोधणे',
        hi: 'विभाग श्रेणी और डुप्लिकेट खोजना',
      );

  String get agentStepSynthTitle => _pick(
        en: 'Synthesize structured draft & SLA',
        mr: 'मसुदा आणि कालावधी तयार करणे',
        hi: 'संरचित ड्राफ़्ट और SLA तैयार करना',
      );

  String get tapToSpeakLabel => _pick(
        en: 'Tap to speak',
        mr: 'बोलण्यासाठी टॅप करा',
        hi: 'बोलने के लिए टैप करें',
      );

  String get listeningStatusLabel => _pick(
        en: 'Listening...',
        mr: 'ऐकत आहे...',
        hi: 'सुन रहा है...',
      );

  String get processingStatusLabel => _pick(
        en: 'Processing...',
        mr: 'प्रक्रिया सुरू आहे...',
        hi: 'प्रोसेस हो रहा है...',
      );

  String get speakingStatusLabel => _pick(
        en: 'Speaking...',
        mr: 'बोलत आहे...',
        hi: 'बोल रहा है...',
      );

  String get analyzingSpeechLabel => _pick(
        en: 'Analyzing speech & routing department...',
        mr: 'आवाज तपासून विभाग निश्चित करत आहे...',
        hi: 'आवाज़ का विश्लेषण कर विभाग तय किया जा रहा है...',
      );

  String get speakAloudOn => _pick(
        en: 'Voice reply ON',
        mr: 'बोलून उत्तर सुरू',
        hi: 'बोलकर उत्तर चालू',
      );

  String get speakAloudMuted => _pick(
        en: 'Voice reply muted',
        mr: 'बोलून उत्तर बंद',
        hi: 'बोलकर उत्तर बंद',
      );

  String get stopSpeakingLabel => _pick(
        en: 'Stop speaking',
        mr: 'बोलणे थांबवा',
        hi: 'बोलना रोकें',
      );

  String get liveAnalysisTitle => _pick(
        en: 'Live AI Voice Analysis',
        mr: 'थेट AI आवाज विश्लेषण',
        hi: 'लाइव AI आवाज़ विश्लेषण',
      );

  String get detectedLanguageLabel => _pick(
        en: 'Detected',
        mr: 'भाषा',
        hi: 'भाषा',
      );

  String get liveTranscriptLabel => _pick(
        en: 'Live transcript',
        mr: 'थेट ऐकलेला मजकूर',
        hi: 'लाइव सुना गया टेक्स्ट',
      );

  String languageDisplayName(String code) {
    switch (code.trim().toLowerCase()) {
      case 'mr':
        return 'मराठी';
      case 'hi':
        return 'हिंदी';
      case 'auto':
        return speechLangAuto;
      default:
        return 'English';
    }
  }

  String missingDetailLabel(String rawKey) {
    switch (rawKey.trim().toLowerCase()) {
      case 'location':
        return _pick(
          en: 'Add Location',
          mr: 'ठिकाण जोडा',
          hi: 'स्थान जोड़ें',
        );
      case 'landmark_or_ward':
        return _pick(
          en: 'Landmark / Ward',
          mr: 'जवळची खूण / प्रभाग',
          hi: 'पास का लैंडमार्क / वार्ड',
        );
      case 'more_description':
        return _pick(
          en: 'More Details',
          mr: 'अधिक माहिती',
          hi: 'अधिक विवरण',
        );
      case 'photo_optional':
        return _pick(
          en: 'Photo (Optional)',
          mr: 'फोटो (ऐच्छिक)',
          hi: 'फ़ोटो (वैकल्पिक)',
        );
      default:
        return rawKey.replaceAll('_', ' ');
    }
  }
}
