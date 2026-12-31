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

/// Dynamic multilingual UI strings (canonical English keys translated via `/translate`).
/// Zero hardcoded Marathi/Hindi translations; populated cleanly by [translationBundleProvider].
class AppStrings {
  const AppStrings._(
    this.language, [
    this._translations = const <String, String>{},
  ]);

  final AppLanguage language;
  final Map<String, String> _translations;

  static AppStrings of(
    AppLanguage language, [
    Map<String, String> translations = const <String, String>{},
  ]) =>
      AppStrings._(language, translations);

  static const Map<String, Map<String, String>> _draftFieldFallbacks = {
    'mr': {
      'Issue Duration': 'समस्येचा कालावधी',
      'People Affected': 'प्रभावित व्यक्तींची संख्या',
      'Priority': 'प्राधान्य',
      'Low': 'कमी',
      'Medium': 'मध्यम',
      'High': 'उच्च',
      'Critical': 'अत्यंत गंभीर',
      'Pending Assessment': 'मूल्यांकन प्रलंबित',
      'Not specified': 'नमूद केलेले नाही',
    },
    'hi': {
      'Issue Duration': 'समस्या की अवधि',
      'People Affected': 'प्रभावित लोगों की संख्या',
      'Priority': 'प्राथमिकता',
      'Low': 'कम',
      'Medium': 'मध्यम',
      'High': 'उच्च',
      'Critical': 'अत्यंत गंभीर',
      'Pending Assessment': 'मूल्यांकन लंबित',
      'Not specified': 'उल्लेख नहीं किया गया',
    },
  };

  String _t(String en) {
    if (language == AppLanguage.en) return en;
    final translated = _translations[en.trim()];
    if (translated != null && translated.trim().isNotEmpty) return translated;
    return _draftFieldFallbacks[language.code]?[en.trim()] ?? en;
  }

  /// Resolve a localized draft field label/value using an explicit draft language code.
  String draftFieldText(String en, String draftLangCode) {
    final code = draftLangCode.trim().toLowerCase();
    if (code.startsWith('mr')) {
      return _draftFieldFallbacks['mr']?[en.trim()] ?? en;
    }
    if (code.startsWith('hi')) {
      return _draftFieldFallbacks['hi']?[en.trim()] ?? en;
    }
    if (language != AppLanguage.en && code.isEmpty) {
      return _t(en);
    }
    return en;
  }

  // Brand & Splash
  String get appName => 'Voice2Fix';

  String get tagline => _t('Speak · Report · Resolve');

  String get empoweringCitizens => _t('Empowering Citizens...');

  String get verifyingSession => _t('Checking your session...');

  String get splashSystemTitle => _t('Agentic AI Grievance System');

  String get splashSystemSubtitle => _t('Your Voice, Our Action');

  String get splashCardSpeak => _t('Speak\nYour Grievance');

  String get splashCardTrack => _t('Track\nYour Complaint');

  String get splashCardResolve => _t('Get\nResolution');

  String get splashCardUpdates => _t('Real-Time\nUpdates');

  String get splashInitializingAi => _t('Initializing Agentic AI...');

  String get splashFooterMotto => _t('A Smarter Grievance Redressal for a Better Tomorrow');

  // Navigation & Tabs
  String get navDashboard => _t('Dashboard');

  String get navVoiceChat => _t('Speak');

  String get navProfile => _t('Profile');

  // Login
  String get signInHeader => _t('Welcome back');

  String get signInSubtitle =>
      _t('Sign in to report civic issues and track their resolution.');

  String get emailLabel => _t('Email address');

  String get emailHint => 'name@example.com';

  String get passwordLabel => _t('Password');

  String get passwordHint => _t('Enter your password');

  String get rememberMe => _t('Remember me');

  String get forgotPasswordLink => _t('Forgot password?');

  String get loginButton => _t('Sign in');

  String get noAccountPrompt => _t("Don't have an account?");

  String get createAccountLink => _t('Create account');

  String get showPasswordLabel => _t('Show password');

  String get hidePasswordLabel => _t('Hide password');

  // Register
  String get createAccountTitle => _t('Create account');

  String get createAccountSubtitle => _t('All four details below are required to register as a citizen');

  String get fullNameLabel => _t('Full name');

  String get fullNameHint => _t('Enter your full name');

  String get mobileLabel => _t('Mobile number');

  String get mobileHint => '+91 98765 43210';

  String get confirmPasswordLabel => _t('Confirm password');

  String get confirmPasswordHint => _t('Re-enter your password');

  String get passwordRuleHint => _t('Minimum 8 characters');

  String get termsPrefix => _t('I agree to the ');

  String get termsLink => _t('Terms & Conditions');

  String get termsAnd => _t(' and ');

  String get privacyLink => _t('Privacy Policy');

  String get termsSheetBody => _t('Your mobile number and email are used only to authenticate your account and send grievance resolution updates. Sensitive reports protect your identity in officer queues.');

  String get createAccountButton => _t('Create account');

  String get alreadyHaveAccount => _t('Already have an account?');

  String get signInLink => _t('Sign in');

  // Forgot & Reset Password
  String get resetPasswordTitle => _t('Reset password');

  String get resetStep1Subtitle => _t('Enter your registered email address to receive a verification code via email');

  String get resetStep2Subtitle => _t('Enter the verification code sent to your email and set a new password');

  String get sendResetCodeButton => _t('Send verification code');

  String get alreadyHaveCodeAction => _t('Already have a code? Enter it now');

  String codeSentBanner(String email) => '${_t('Verification code sent to')} $email. ${_t('Check your inbox or spam folder.')}';

  String get changeEmailAction => _t('Change email');

  String get verificationCodeLabel => _t('Verification code');

  String get verificationCodeHint => _t('Enter 6-digit code');

  String get newPasswordLabel => _t('New password');

  String get confirmNewPasswordLabel => _t('Confirm new password');

  String get resendCodeButton => _t('Resend code');

  String resendCooldown(int seconds) => '${_t('Resend in')} ${seconds}s';

  String get updatePasswordButton => _t('Update password');

  String get passwordUpdatedTitle => _t('Password updated');

  String get passwordUpdatedBody => _t('Your password has been reset. You can now sign in with your new credentials.');

  String get backToSignIn => _t('Back to sign in');

  // Validation messages
  String get errFullNameRequired => _t('Full name is required');

  String get errFullNameTooShort => _t('Enter at least 2 characters');

  String get errEmailRequired => _t('Email address is required');

  String get errEmailInvalid => _t('Enter a valid email address');

  String get errMobileRequired => _t('Mobile number is required');

  String get errMobileInvalid => _t('Enter a valid 10 to 15 digit mobile number');

  String get errPasswordRequired => _t('Password is required');

  String get errPasswordMinLength => _t('Password must be at least 8 characters');

  String get errConfirmPasswordRequired => _t('Please confirm your password');

  String get errPasswordMismatch => _t('Passwords do not match');

  String get errTermsRequired => _t('Accept the Terms & Conditions and Privacy Policy to continue');

  String get errCodeRequired => _t('Verification code is required');

  String get errCodeInvalid => _t('Enter the complete verification code from your email');

  // Common & Errors
  String get errNetwork => _t('Unable to connect right now. Please check your internet connection and try again.');

  String get errTimeout => _t('This is taking longer than expected. Please try again in a moment.');

  String get errUnexpected => _t('Something went wrong. Please try again in a moment.');

  String get closeLabel => _t('Close');
  String get backLabel => _t('Back');
  String get languageLabel => _t('Language');
  String get themeLabel => _t('Theme');
  String get themeSystem => _t('System');
  String get themeLight => _t('Light');
  String get themeDark => _t('Dark');
  String get themeBlack => _t('Black');
  String get themeGrey => _t('Grey');
  String get signOut => _t('Sign out');

  // Status labels
  String get statusPending => _t('Pending');
  String get statusReceived =>
      _t('Received');
  String get statusAssigned =>
      _t('Assigned');
  String get statusInProgress =>
      _t('In progress');
  String get statusResolved =>
      _t('Resolved');
  String get statusClosed =>
      _t('Closed');
  String get statusReopened =>
      _t('Reopened');
  String get statusSevere => _t('Severe');

  // Urgency labels
  String get urgencyLow => _t('Low');
  String get urgencyMedium => _t('Medium');
  String get urgencyHigh => _t('High');
  String get urgencyCritical =>
      _t('Critical');

  // Common Phase 2 Actions & States
  String get retryLabel =>
      _t('Retry');
  String get saveChanges =>
      _t('Save changes');
  String get cancelLabel =>
      _t('Cancel');
  String get confirmLabel =>
      _t('Confirm');
  String get notificationsTitle =>
      _t('Notifications');
  String get markAllRead =>
      _t('Mark all read');
  String get noNotifications => _t('No new notifications right now');

  // Voice Chat & Intake
  String get chatGreeting => _t('Namaskar. Tell me your civic problem by voice or text in Marathi, Hindi, or English.');
  String get chatSubtitle => _t('AI Civic Intake Assistant');
  String get chatHint => _t('Type or speak your complaint...');
  String get listenLabel => _t('Listen');
  String get readAloudTooltip => _t('Read aloud');
  String get sendMessageTooltip => _t('Send message');
  String get toggleVoiceAssistantTooltip => _t('Toggle AI Voice Assistant');
  String get attachPhotoTooltip => _t('Attach evidence photo');
  String get aiDraftBadge => _t('AI-generated draft · Please verify');
  String get aiConfidenceLabel => _t('AI confidence');
  String get draftLabel => _t('DRAFT');
  String draftHistoryLabel(int count) => '${_t('Draft history')} ($count)';
  String get notSubmittedYet => _t('Not submitted yet');
  String get mainCategoryField => _t('Main category');
  String get pendingReviewField => _t('Pending review');
  String get categoryField => _t('Category');
  String get locationField => _t('Location');
  String get urgencyField =>
      _t('Urgency');
  String get descriptionField =>
      _t('Description');
  String get wardField => _t('Ward / landmark (optional)');
  String get missingDetailsField => _t('Missing details');
  String get photosField => _t('Photos');
  String get addPhotoLabel =>
      _t('Add photo');
  String get readMore =>
      _t('Read more');
  String get showLess =>
      _t('Show less');
  String get bilingualOriginal =>
      _t('Original');
  String get bilingualEnglish =>
      _t('English');
  String get bilingualShowEn => _t('Show EN');
  String get confirmSubmitDraft => _t('Confirm & Submit');
  String get editModifyDraft => _t('Edit / Modify Draft');
  String get cancelDraft => _t('Cancel Draft');
  String get confirmDraftSheetTitle => _t('Submit this grievance?');
  String get confirmDraftSheetBody => _t('Only after your confirmation will this draft become an official GRV ticket routed to the responsible department.');
  String get cancelDraftSheetTitle => _t('Cancel this draft?');
  String get cancelDraftSheetBody => _t('The draft will be marked cancelled in the audit log. You can start a new complaint anytime.');
  String get draftCancelledMessage => _t('Draft cancelled. Start a new complaint anytime.');
  String get ticketCreatedTitle => _t('Grievance submitted');
  String get viewComplaintDetails => _t('View Complaint Details');
  String get startNewComplaint => _t('New Complaint');
  String get sensitiveNotice => _t('Identity protection applies. Sensitive cases are handled strictly by authorized human officers.');
  String get queuedOfflineNote => _t('Offline — queued to retry when connected');

  // Modify Draft Screen
  String get modifyDraftTitle => _t('Modify Draft');
  String get modifyViaChat => _t('Chat (Voice/Text)');
  String get editManually => _t('Edit Manually');
  String get modifyChatPrompt => _t('What would you like to change? (e.g., update location or change urgency)');
  String get modifyInstructionHint => _t('Describe your change...');
  String get changedBadge => _t('Changed');
  String get aiPolishButton => _t('AI Polish');
  String get polishCompareTitle => _t('Compare wording');
  String get polishYours =>
      _t('Yours');
  String get polishImproved =>
      _t('Improved');
  String get polishSameFactsNote => _t('Improves grammar and clarity while keeping your exact facts.');
  String get useImproved => _t('Use improved');
  String get keepMine =>
      _t('Keep mine');
  String get addEvidenceSection => _t('Add Evidence & Manage Photos');
  String get cameraSource => _t('Camera');
  String get gallerySource => _t('Gallery');
  String get sampleEvidenceSource =>
      _t('Civic Sample');
  String get gpsSource =>
      _t('GPS Pin');
  String get pickSampleTitle => _t('Attach civic sample photo');
  String get imageCrop => _t('Crop');
  String get imageEnhance => _t('Enhance');
  String get imageRotate => _t('Rotate');
  String get imageCompress =>
      _t('Compress');
  String get imageRemove => _t('Remove');
  String get exifStrippedNote => _t('EXIF location stripped · compressed under 5 MB');
  String get modifiedFieldsTitle => _t('Modified Fields');
  String get draftVersionHistoryTitle => _t('Draft Version History');
  String get confirmUpdateButton => _t('Confirm Update');
  String get continueEditingButton => _t('Continue Editing');
  String get useGpsTooltip => _t('Use current GPS location');

  // Dashboard
  String greetingForHour(int hour, String name) {
    final cleanName = name.trim().isEmpty ? '' : ', ${name.trim()}';
    if (hour < 12) {
      return '${_t('Good morning')}$cleanName';
    }
    if (hour < 17) {
      return '${_t('Good afternoon')}$cleanName';
    }
    return '${_t('Good evening')}$cleanName';
  }

  String get totalComplaints => _t('Total complaints');
  String get last7DaysLabel => _t('Last 7 days');
  String get newComplaintAction => _t('New Complaint');
  String get complaintsByCategory => _t('Complaints by category');
  String get recentComplaints => _t('Recent Complaints');
  String get filterAll => _t('All');
  String get noComplaintsYet => _t('No grievances reported yet');
  String get startComplaintCta => _t('File New Report');

  String get helpTitle => _t('Help: how to report a problem');

  String get speakYourIssue => _t('Speak Your Issue');

  String get channelVoice => _t('Voice');

  String get channelPhoto => _t('Photo');

  String get channelText => _t('Text');

  String get channelPhone => _t('Phone Call');

  String get channelWebsite => _t('Website');

  String get notAvailableLabel => _t('not available');

  String get photoNeedsDraft => _t('Describe the problem first. Then you can add a photo to your report.');

  String get whatsAppNotSetUp => _t('The WhatsApp number is not set up in this app yet. Please use voice or text.');

  String get whatsAppOpenFailed => _t('WhatsApp could not be opened on this phone.');

  String get phoneUnavailable => _t('Reporting by phone call is not available yet. Please use voice or text.');

  String get websiteUnavailable => _t('Citizens cannot report on the website. Please use this app.');

  String get smsUnavailable => _t('Reporting by SMS is not available yet. Please use voice or text.');

  String get dashboardSubtitle => _t('Track and manage your reports easily');

  String get reportsFiledLabel => _t('Reports Filed');

  String get underReviewLabel => _t('Under Review');

  String get fileNewReportTitle => _t('File New Report');

  String get fileNewReportSubtitle => _t('Report instantly by voice or text');

  String get trackExistingReportsTitle => _t('Track Existing Reports');

  String get trackExistingReportsSubtitle => _t('Check status & updates');

  String get discoverAndLearn => _t('Discover & Learn');

  String get viewAllLabel => _t('View All');

  String get myReportsTitle => _t('My Reports');

  String get learnDraftTitle => _t('Draft Reports');

  String get learnDraftSubtitle => _t('Verify AI drafts');

  String get learnDraftBody => _t('Every voice or text message creates a versioned draft (DRF). Only after you review category, location, and urgency and tap Confirm will an official ticket be routed to the municipal department.');

  String get learnVoiceTitle => _t('Information Reporting');

  String get learnVoiceSubtitle => _t('Photo & landmark');

  String get learnVoiceBody => _t('Mention the ward or nearest landmark and attach a compressed photo. EXIF location metadata is automatically stripped for citizen privacy before upload.');

  String get learnSlaTitle => _t('Grievance Guidelines');

  String get learnSlaSubtitle => _t('Know your rights');

  String get learnSlaBody => _t('Each department tracks a target resolution deadline. Once resolved, you can confirm closure or dispute to reopen for human officer inspection.');

  String get voiceEmptyPrompt => _t('Tap the mic and describe the problem');

  // Profile
  String get editProfile => _t('Edit Profile');
  String get segmentInfo => _t('Info');
  String get segmentHistory => _t('History');
  String get segmentUpdates => _t('Updates');
  String get personalInfoTitle => _t('Citizen details');
  String get pseudonymLabel => _t('Protected ID');
  String get accountSecurityTitle => _t('Email & Security');
  String get changeEmailActionTitle => _t('Change Email');
  String get changeEmailSubtitle => _t('Verify current password and receive confirmation via email');
  String get resetPasswordViaEmail => _t('Reset Password via Email');
  String get resetPasswordSubtitle => _t('Send a 6-digit verification token to your email');
  String get currentPasswordLabel => _t('Current password');
  String get newEmailLabel => _t('New email address');
  String get emailUpdatedSuccess => _t('Email updated and confirmation sent to your inbox');
  String get searchHistoryHint => _t('Search complaints by ID or location');
  String get notificationChannelsTitle => _t('Notification channels');
  String get pushAlerts =>
      _t('In-app & Push');
  String get emailAlerts =>
      _t('Email updates');
  String get whatsappAlerts => _t('WhatsApp updates');

  // Complaint Detail & Dispute
  String get complaintDetailsTitle => _t('Complaint Details');
  String get departmentLabel =>
      _t('Department');
  String get slaDeadlineLabel => _t('Target SLA');
  String get statusStepperTitle => _t('Resolution Progress');
  String get stageReported => _t('Reported');
  String get stageScreened =>
      _t('Policy Screened');
  String get stageAssigned =>
      _t('Assigned');
  String get stageInProgress =>
      _t('In Progress');
  String get stageResolved => _t('Resolved');
  String get stageClosed => _t('Closed');
  String get evidencePhotosTitle => _t('Evidence & Work Photos');
  String get beforeLabel => _t('Before');
  String get afterWorkLabel =>
      _t('After Work');
  String get auditTimelineTitle => _t('Audit Timeline');
  String get actorAiLabel =>
      _t('AI_SYSTEM');
  String get actorHumanLabel =>
      _t('HUMAN');
  String get actorDepartmentLabel =>
      _t('DEPARTMENT');
  String get actorCitizenLabel => _t('CITIZEN');
  String get aiSummaryUnverified => _t('AI summary · unverified');
  String get resolutionCheckTitle => _t('Confirm or Dispute Resolution');
  String get confirmResolutionButton => _t('Confirm Resolution');
  String get disputeResolutionButton => _t('Dispute Resolution');
  String get disputeModalTitle => _t('Dispute & Reopen Grievance');
  String get disputeModalSubtitle => _t('Disputing automatically reopens this ticket and escalates it for human officer verification.');
  String get disputeReasonLabel => _t('Reason for dispute');
  String get disputeReasonHint => _t('Describe what remains unresolved...');
  String get disputeSubmitButton => _t('Submit Dispute & Reopen');
  String get resolutionConfirmedBanner => _t('Thank you. Ticket closed after your confirmation.');
  String get ticketReopenedBanner => _t('Ticket reopened for human inspection.');

  // Shell preview (Phase 1 placeholder for /app)
  String get citizenSessionReady => _t('Authenticated session active');

  String get phase1ShellSubtitle => _t('Voice Chat, Dashboard, and Profile tabs connect here.');

  // Live Multilingual Voice Input, Analysis & Spoken TTS
  String get speechLangAuto => _t('Auto');
  String get speechLangEn => 'EN';
  String get speechLangHi => 'हिंदी';
  String get speechLangMr => 'मराठी';

  String get listeningLiveLabel => _t('Listening live in English, Hindi & Marathi...');

  String get aiVoiceAssistantLabel => _t('AI Voice Assistant');

  String get agentPlanningRunningTitle => _t('AI Agents are analyzing...');

  String get agentPlanningDoneTitle => _t('AI Multi-Agent Analysis');

  String get agentAnalysisErrorTitle => _t('Analysis could not finish');

  String get agentAnalysisCompleteTitle => _t('Analysis complete');

  String get voiceSettingsTitle => _t('Voice settings');

  String get appSettingsTitle => _t('App settings');

  String get aiSettingsTitle => _t('AI settings');

  String get aiSettingsSubtitle =>
      _t('Personalize how Voice2Fix listens, understands and responds.');

  String get speakingLanguageTitle => _t('Speaking language');

  String get speakingLanguageHelp =>
      _t('Language used for speech recognition.');

  String get responseLanguageTitle => _t('AI response language');

  String get responseLanguageHelp =>
      _t('Language used for AI text and voice replies.');

  String get sameAsSpeakingLabel => _t('Same as my speaking language');

  String get voiceRepliesTitle => _t('Voice replies');

  String get continuousConversationLabel => _t('Continuous conversation');

  String get continuousConversationHelp =>
      _t('Listen again after AI finishes speaking');

  String get allowInterruptionsLabel => _t('Allow interruptions');

  String get allowInterruptionsHelp =>
      _t('Interrupt AI by speaking naturally');

  String get pauseSensitivityTitle => _t('Speaking pause sensitivity');

  String get pauseFastLabel => _t('Fast');

  String get pauseAdaptiveLabel => _t('Adaptive');

  String get pauseRelaxedLabel => _t('Relaxed');

  String get pauseRecommendedNote =>
      _t('Adaptive is recommended for detailed grievances.');

  String get applicationLanguageTitle => _t('Application language');

  String get applicationLanguageHelp => _t('Changes interface labels only.');

  String get currentConfigTitle => _t('Current configuration');

  String get configRecognitionLabel => _t('Recognition');

  String get configAiResponseLabel => _t('AI response');

  String get configInterfaceLabel => _t('Interface');

  String get configPauseDetectionLabel => _t('Pause detection');

  String get durationField => _t('Issue Duration');

  String get householdsField => _t('People Affected');

  String get priorityLabel => _t('Priority');

  String get priorityPending => _t('Pending Assessment');

  String get notSpecified => _t('Not specified');

  String get recentChatsTitle => _t('Recent chats');

  String get newChatLabel => _t('New chat');

  String get noRecentChats => _t('No saved chats yet.');

  String recentChatMessageCount(int count) => '$count ${_t('messages')}';

  String get spokenLanguageLabel => _t('Spoken language');

  String get voiceSettingsDescription => _t('Voice messages always receive a spoken reply. These options control typed replies and listening behavior.');

  String get listenAgainAutomaticallyLabel => _t('Listen again after each reply');

  String get autoSpeakRepliesDescription => _t('Speak typed answers automatically');

  String get agentStepIntakeTitle => _t('Understand speech & extract facts');

  String get agentStepPolicyTitle => _t('Verify civic policy & safety rules');

  String get agentStepVectorTitle => _t('Search civic categories & duplicates');

  String get agentStepSynthTitle => _t('Synthesize structured draft & SLA');

  String get listeningStatusLabel => _t('Listening...');

  String get speakingStatusLabel => _t('Speaking...');

  String get analyzingSpeechLabel => _t('Analyzing speech & routing department...');
  String get thinkingLabel => _t('Thinking...');

  String get researchingLabel => _t('Researching...');

  String get happyStatusLabel => _t('Found & Ready!');

  String get notFoundStatusLabel => _t('Sorry · Not found');

  String get speakAloudOn => _t('Voice reply ON');

  String get speakAloudMuted => _t('Voice reply muted');

  String get stopSpeakingLabel => _t('Stop speaking');

  String get liveAnalysisTitle => _t('Live AI Voice Analysis');

  String get detectedLanguageLabel => _t('Detected');

  String get liveTranscriptLabel => _t('Live transcript');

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
        return _t('Add Location');
      case 'landmark_or_ward':
        return _t('Landmark / Ward');
      case 'more_description':
        return _t('More Details');
      case 'photo_optional':
        return _t('Photo (Optional)');
      default:
        return rawKey.replaceAll('_', ' ');
    }
  }

  String get askOrReportHint => _t('Ask anything, check status, or describe a problem...');

  String get askOrReportListeningHint => _t('Listening live · speak or type...');

  String get voice3dTitle => _t('3D Voice AI');

  String get voice3dBackToChat => _t('Back to Chat');

  String get manualReportButton => _t('Manual Form');

  String get manualStartTitle => _t('Create Manual Report');

  String get manualSubmitAnalyze => _t('Submit & Verify with AI');

  String get manualAiHint => _t('Fill details manually — AI Agents will verify, classify, and route automatically.');

  String get queryModeBadge => _t('AI Query Answer');

  String get grievanceModeBadge => _t('AI Grievance Report');

  String get starterAskStatus => _t('Check my report status');

  String get starterReportIssue => _t('Report water leak (Varunthil Rd)');

  String get starterOpenVoice3d => _t('3D Voice AI');

  String get starterHelpHow => _t('How fast are potholes fixed?');

  String get liveTalkOnLabel => _t('Live Talk: ON');

  String get liveTalkOffLabel => _t('Live Talk: OFF');

  String get aiAgentBadgeLabel => _t('AI Agent');

  String get assistantSubtitle => _t('Your AI Voice Assistant');

  String get voice3dBubbleHere => _t("I'm here! Please tell me your issue...");

  String get voice3dSpeakClearly => _t('Please speak clearly');

  String get voice3dReadyNext => _t('How else can I help you?');

  String get ctrlRotate => _t('Rotate');
  String get ctrlZoom => _t('Zoom');
  String get ctrlMove => _t('Move');
  String get ctrlReset => _t('Reset');

  String get talukaField => _t('Taluka');
  String get localityField =>
      _t('Locality');
  String get priorityField =>
      _t('Priority');
  String get subcategoryField =>
      _t('Subcategory');
  String get grievanceIdField =>
      _t('Grievance ID');
  String get grievanceRegisteredTitle => _t('Grievance registered');
  String get trackStatusLabel =>
      _t('Track status');
  String get viewDetailsLabel =>
      _t('View details');
  String get copyIdLabel =>
      _t('Copy ID');
  String get copiedIdBanner => _t('Grievance ID copied to clipboard');
  String get addSupportingPhotoLabel => _t('Add supporting photo');
  String get optionalPhotoPrompt => _t('Would you like to attach a photo of the issue?');
  String get continueWithoutPhotoLabel => _t('Continue without photo');
  String get planStepIntent => _t('Analyze request and detect language');
  String get planStepCatalog => _t('Match department & category master');
  String get planStepExtract => _t('Extract issue, taluka & locality');
  String get planStepDraft => _t('Synthesize grievance confirmation draft');
  String get executingToolLabel => _t('Executing tool:');
  String get askAiLabel => _t('Ask AI');
  String stageOfLabel(int current, int total) =>
      '${_t('Stage')} $current ${_t('of')} $total';
  String stepsCountLabel(int count) => '$count ${_t('steps')}';
  String get upcomingStageLabel => _t('Upcoming');
  String get currentStageLabel => _t('Current stage');
  String get completedStageLabel => _t('Completed');

  static const List<String> translatableCatalog = <String>[
    'Help: how to report a problem',
    'Speak Your Issue',
    'Voice',
    'Photo',
    'Text',
    'Phone Call',
    'Website',
    'not available',
    'Describe the problem first. Then you can add a photo to your report.',
    'The WhatsApp number is not set up in this app yet. Please use voice or text.',
    'WhatsApp could not be opened on this phone.',
    'Reporting by phone call is not available yet. Please use voice or text.',
    'Citizens cannot report on the website. Please use this app.',
    'Reporting by SMS is not available yet. Please use voice or text.',
    'Speak · Report · Resolve',
    'Empowering Citizens...',
    'Checking your session...',
    'Agentic AI Grievance System',
    'Your Voice, Our Action',
    'Speak\nYour Grievance',
    'Track\nYour Complaint',
    'Get\nResolution',
    'Real-Time\nUpdates',
    'Initializing Agentic AI...',
    'A Smarter Grievance Redressal for a Better Tomorrow',
    'Dashboard',
    'Speak',
    'Profile',
    'Welcome back',
    'Sign in to report civic issues and track their resolution.',
    'Email address',
    'Password',
    'Enter your password',
    'Remember me',
    'Forgot password?',
    'Sign in',
    "Don't have an account?",
    'Create account',
    'Show password',
    'Hide password',
    'All four details below are required to register as a citizen',
    'Full name',
    'Enter your full name',
    'Mobile number',
    'Confirm password',
    'Re-enter your password',
    'Minimum 8 characters',
    'I agree to the ',
    'Terms & Conditions',
    ' and ',
    'Privacy Policy',
    'Your mobile number and email are used only to authenticate your account and send grievance resolution updates. Sensitive reports protect your identity in officer queues.',
    'Already have an account?',
    'Reset password',
    'Enter your registered email address to receive a verification code via email',
    'Enter the verification code sent to your email and set a new password',
    'Send verification code',
    'Already have a code? Enter it now',
    'Verification code sent to',
    'Check your inbox or spam folder.',
    'Change email',
    'Verification code',
    'Enter 6-digit code',
    'New password',
    'Confirm new password',
    'Resend code',
    'Resend in',
    'Update password',
    'Password updated',
    'Your password has been reset. You can now sign in with your new credentials.',
    'Back to sign in',
    'Full name is required',
    'Enter at least 2 characters',
    'Email address is required',
    'Enter a valid email address',
    'Mobile number is required',
    'Enter a valid 10 to 15 digit mobile number',
    'Password is required',
    'Password must be at least 8 characters',
    'Please confirm your password',
    'Passwords do not match',
    'Accept the Terms & Conditions and Privacy Policy to continue',
    'Verification code is required',
    'Enter the complete verification code from your email',
    'Unable to connect right now. Please check your internet connection and try again.',
    'This is taking longer than expected. Please try again in a moment.',
    'Something went wrong. Please try again in a moment.',
    'Close',
    'Back',
    'Language',
    'Theme',
    'System',
    'Light',
    'Dark',
    'Black',
    'Grey',
    'Sign out',
    'Pending',
    'Received',
    'Assigned',
    'In progress',
    'Resolved',
    'Closed',
    'Reopened',
    'Severe',
    'Low',
    'Medium',
    'High',
    'Critical',
    'Retry',
    'Save changes',
    'Cancel',
    'Confirm',
    'Notifications',
    'Mark all read',
    'No new notifications right now',
    'Namaskar. Tell me your civic problem by voice or text in Marathi, Hindi, or English.',
    'AI Civic Intake Assistant',
    'Type or speak your complaint...',
    'Listen',
    'Read aloud',
    'Send message',
    'Toggle AI Voice Assistant',
    'Attach evidence photo',
    'AI-generated draft · Please verify',
    'AI confidence',
    'DRAFT',
    'Draft history',
    'Not submitted yet',
    'Main category',
    'Pending review',
    'Category',
    'Location',
    'Urgency',
    'Description',
    'Ward / landmark (optional)',
    'Missing details',
    'Photos',
    'Add photo',
    'Read more',
    'Show less',
    'Original',
    'English',
    'Show EN',
    'Confirm & Submit',
    'Edit / Modify Draft',
    'Cancel Draft',
    'Submit this grievance?',
    'Only after your confirmation will this draft become an official GRV ticket routed to the responsible department.',
    'Cancel this draft?',
    'The draft will be marked cancelled in the audit log. You can start a new complaint anytime.',
    'Draft cancelled. Start a new complaint anytime.',
    'Grievance submitted',
    'View Complaint Details',
    'New Complaint',
    'Identity protection applies. Sensitive cases are handled strictly by authorized human officers.',
    'Offline — queued to retry when connected',
    'Modify Draft',
    'Chat (Voice/Text)',
    'Edit Manually',
    'What would you like to change? (e.g., update location or change urgency)',
    'Describe your change...',
    'Changed',
    'AI Polish',
    'Compare wording',
    'Yours',
    'Improved',
    'Improves grammar and clarity while keeping your exact facts.',
    'Use improved',
    'Keep mine',
    'Add Evidence & Manage Photos',
    'Camera',
    'Gallery',
    'Civic Sample',
    'GPS Pin',
    'Attach civic sample photo',
    'Crop',
    'Enhance',
    'Rotate',
    'Compress',
    'Remove',
    'EXIF location stripped · compressed under 5 MB',
    'Modified Fields',
    'Draft Version History',
    'Confirm Update',
    'Continue Editing',
    'Use current GPS location',
    'Good morning',
    'Good afternoon',
    'Good evening',
    'Total complaints',
    'Last 7 days',
    'Complaints by category',
    'Recent Complaints',
    'All',
    'No grievances reported yet',
    'File New Report',
    'Track and manage your reports easily',
    'Reports Filed',
    'Under Review',
    'Report instantly by voice or text',
    'Track Existing Reports',
    'Check status & updates',
    'Discover & Learn',
    'View All',
    'My Reports',
    'Draft Reports',
    'Verify AI drafts',
    'Every voice or text message creates a versioned draft (DRF). Only after you review category, location, and urgency and tap Confirm will an official ticket be routed to the municipal department.',
    'Information Reporting',
    'Photo & landmark',
    'Mention the ward or nearest landmark and attach a compressed photo. EXIF location metadata is automatically stripped for citizen privacy before upload.',
    'Grievance Guidelines',
    'Know your rights',
    'Each department tracks a target resolution deadline. Once resolved, you can confirm closure or dispute to reopen for human officer inspection.',
    'Tap the mic and describe the problem',
    'Edit Profile',
    'Info',
    'History',
    'Updates',
    'Citizen details',
    'Protected ID',
    'Email & Security',
    'Change Email',
    'Verify current password and receive confirmation via email',
    'Reset Password via Email',
    'Send a 6-digit verification token to your email',
    'Current password',
    'New email address',
    'Email updated and confirmation sent to your inbox',
    'Search complaints by ID or location',
    'Notification channels',
    'In-app & Push',
    'Email updates',
    'WhatsApp updates',
    'Complaint Details',
    'Department',
    'Target SLA',
    'Resolution Progress',
    'Reported',
    'Policy Screened',
    'In Progress',
    'Evidence & Work Photos',
    'Before',
    'After Work',
    'Audit Timeline',
    'AI_SYSTEM',
    'HUMAN',
    'DEPARTMENT',
    'CITIZEN',
    'AI summary · unverified',
    'Confirm or Dispute Resolution',
    'Confirm Resolution',
    'Dispute Resolution',
    'Dispute & Reopen Grievance',
    'Disputing automatically reopens this ticket and escalates it for human officer verification.',
    'Reason for dispute',
    'Describe what remains unresolved...',
    'Submit Dispute & Reopen',
    'Thank you. Ticket closed after your confirmation.',
    'Ticket reopened for human inspection.',
    'Authenticated session active',
    'Voice Chat, Dashboard, and Profile tabs connect here.',
    'Auto',
    'Listening live in English, Hindi & Marathi...',
    'AI Voice Assistant',
    'AI Agents are analyzing...',
    'AI Multi-Agent Analysis',
    'Analysis could not finish',
    'Analysis complete',
    'Voice settings',
    'App settings',
    'AI settings',
    'Personalize how Voice2Fix listens, understands and responds.',
    'Speaking language',
    'Language used for speech recognition.',
    'AI response language',
    'Language used for AI text and voice replies.',
    'Same as my speaking language',
    'Voice replies',
    'Continuous conversation',
    'Listen again after AI finishes speaking',
    'Allow interruptions',
    'Interrupt AI by speaking naturally',
    'Speaking pause sensitivity',
    'Fast',
    'Adaptive',
    'Relaxed',
    'Adaptive is recommended for detailed grievances.',
    'Application language',
    'Changes interface labels only.',
    'Current configuration',
    'Recognition',
    'AI response',
    'Interface',
    'Pause detection',
    'Issue Duration',
    'People Affected',
    'Priority',
    'Pending Assessment',
    'Not specified',
    'Recent chats',
    'New chat',
    'No saved chats yet.',
    'messages',
    'Spoken language',
    'Voice messages always receive a spoken reply. These options control typed replies and listening behavior.',
    'Listen again after each reply',
    'Speak typed answers automatically',
    'Understand speech & extract facts',
    'Verify civic policy & safety rules',
    'Search civic categories & duplicates',
    'Synthesize structured draft & SLA',
    'Listening...',
    'Speaking...',
    'Analyzing speech & routing department...',
    'Thinking...',
    'Researching...',
    'Found & Ready!',
    'Sorry · Not found',
    'Voice reply ON',
    'Voice reply muted',
    'Stop speaking',
    'Live AI Voice Analysis',
    'Detected',
    'Live transcript',
    'Add Location',
    'Landmark / Ward',
    'More Details',
    'Photo (Optional)',
    'Ask anything, check status, or describe a problem...',
    'Listening live · speak or type...',
    '3D Voice AI',
    'Back to Chat',
    'Manual Form',
    'Create Manual Report',
    'Submit & Verify with AI',
    'Fill details manually — AI Agents will verify, classify, and route automatically.',
    'AI Query Answer',
    'AI Grievance Report',
    'Check my report status',
    'Report water leak (Varunthil Rd)',
    'How fast are potholes fixed?',
    'Live Talk: ON',
    'Live Talk: OFF',
    'AI Agent',
    'Your AI Voice Assistant',
    "I'm here! Please tell me your issue...",
    'Please speak clearly',
    'How else can I help you?',
    'Zoom',
    'Move',
    'Reset',
    'Taluka',
    'Locality',
    'Priority',
    'Subcategory',
    'Grievance ID',
    'Grievance registered',
    'Track status',
    'View details',
    'Copy ID',
    'Grievance ID copied to clipboard',
    'Add supporting photo',
    'Would you like to attach a photo of the issue?',
    'Continue without photo',
    'Analyze request and detect language',
    'Match department & category master',
    'Extract issue, taluka & locality',
    'Synthesize grievance confirmation draft',
    'Executing tool:',
    'Ask AI',
    'Stage',
    'of',
    'steps',
    'Upcoming',
    'Current stage',
    'Completed',
  ];
}
