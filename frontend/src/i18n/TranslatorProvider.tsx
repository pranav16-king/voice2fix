import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { apiClient } from '../api/client';
import type { TranslateResponse } from '../api/types';

export type Lang = 'en' | 'mr' | 'hi';

export interface LanguageOption {
  code: Lang;
  label: string;
  nativeLabel: string;
}

export const LANGUAGE_OPTIONS: LanguageOption[] = [
  { code: 'en', label: 'EN', nativeLabel: 'English' },
  { code: 'mr', label: 'मराठी', nativeLabel: 'मराठी' },
  { code: 'hi', label: 'हिंदी', nativeLabel: 'हिंदी' },
];

const LANG_STORAGE_KEY = 'v2f_lang';
const DEVANAGARI_REGEX = /[\u0900-\u097F]/;

export const STATIC_TRANSLATIONS: Record<'mr' | 'hi', Record<string, string>> = {
  mr: {
    // Brand & Shell
    'Voice2Fix Command': 'वॉईस2फिक्स कमांड',
    'Command Centre': 'कमांड सेंटर',
    'Department Portal': 'विभाग पोर्टल',
    'Civic Grievance Operations': 'नागरी तक्रार संचालन',
    'Sign out': 'बाहेर पडा',
    'Account security': 'खाते सुरक्षा',
    'Theme': 'थीम',
    'Appearance': 'दिसणे',
    'Light': 'प्रकाश',
    'Dark': 'गडद',
    'System': 'सिस्टम',
    'Violet': 'जांभळा',
    'Ocean': 'सागर',
    'Forest': 'वन',
    'Sunset': 'सूर्यास्त',
    'Collapse sidebar': 'साइडबार लहान करा',
    'Expand sidebar': 'साइडबार मोठा करा',
    'Open navigation': 'नेव्हिगेशन उघडा',
    'Close navigation': 'नेव्हिगेशन बंद करा',
    'Live': 'थेट',
    'Connecting': 'जोडत आहे',
    'Offline': 'ऑफलाइन',

    // Navigation — Command Centre
    'Overview': 'आढावा',
    'Review Queue': 'पुनरावलोकन रांग',
    'Cases & Evidence': 'प्रकरणे व पुरावे',
    'Duplicate Groups & Map': 'समान गट व नकाशा',
    'Predictive SLA': 'अंदाजित एसएलए',
    'Actions & Outbox': 'कारवाया व आउटबॉक्स',
    'Departments & Assets': 'विभाग व मालमत्ता',
    'Audit & Traces': 'लेखापरीक्षण व ट्रेस',
    'Policy Config': 'धोरण सेटिंग्ज',

    // Navigation — Department
    'Department Workspace': 'विभाग कार्यक्षेत्र',
    'Work Orders': 'कामाचे आदेश',
    'Department Account & Email': 'विभाग खाते व ईमेल',

    // Roles
    'Admin': 'प्रशासक',
    'Officer': 'अधिकारी',
    'Sensitive Cell': 'संवेदनशील कक्ष',
    'Supervisor': 'पर्यवेक्षक',
    'Department Officer': 'विभाग अधिकारी',
    'Citizen': 'नागरिक',

    // Login & Auth
    'Sign in to Voice2Fix': 'वॉईस2फिक्समध्ये साइन इन करा',
    'Voice2Fix': 'वॉईस2फिक्स',
    'Smarter Grievance Management': 'स्मार्ट तक्रार निवारण प्रणाली',
    'Voice2Fix Grievance Operations': 'वॉईस2फिक्स तक्रार संचालन',
    'Policy-gated triage, SLA oversight, and department work-order fulfillment': 'धोरण-आधारित वर्गीकरण, एसएलए देखरेख आणि विभाग कार्य पूर्णता',
    'Choose your portal and authenticate with your assigned email': 'तुमचे पोर्टल निवडा आणि नेमलेल्या ईमेलने साइन इन करा',
    'Review policy gates, duplicate clusters, and SLA risks': 'धोरण नियम, समान गट आणि एसएलए जोखीम तपासा',
    'Department Officers': 'विभाग अधिकारी',
    'Accept assigned work orders, update field progress, and upload photos': 'नेमलेले कामाचे आदेश स्वीकारा, प्रगती अद्ययावत करा आणि फोटो अपलोड करा',
    'Forgot password?': 'पासवर्ड विसरलात?',
    'Command Centre Login': 'कमांड सेंटर लॉगिन',
    'Department Officer Login': 'विभाग अधिकारी लॉगिन',
    'Select department': 'विभाग निवडा',
    'Loading departments': 'विभाग लोड होत आहेत',
    'Email address': 'ईमेल पत्ता',
    'Password': 'पासवर्ड',
    'Sign in': 'साइन इन करा',
    'Signing in': 'साइन इन होत आहे',
    'Forgot password': 'पासवर्ड विसरलात',
    'Reset password via Brevo email': 'ब्रेव्हो ईमेलद्वारे पासवर्ड रीसेट करा',
    'Back to sign in': 'लॉगिनवर परत जा',
    'Send reset link': 'रीसेट लिंक पाठवा',
    'Reset token / verification code': 'रीसेट टोकन / पडताळणी कोड',
    'New password': 'नवीन पासवर्ड',
    'Confirm new password': 'नवीन पासवर्डची पुष्टी करा',
    'Confirm password reset': 'पासवर्ड रीसेट निश्चित करा',
    'Change Email': 'ईमेल बदला',
    'Reset Password': 'पासवर्ड रीसेट करा',
    'New email address': 'नवीन ईमेल पत्ता',
    'Current password': 'सध्याचा पासवर्ड',
    'Update email & send verification': 'ईमेल अद्ययावत करा व पडताळणी पाठवा',
    'Send reset email': 'रीसेट ईमेल पाठवा',
    'Cancel': 'रद्द करा',
    'Close': 'बंद करा',
    'Save changes': 'बदल जतन करा',

    // Department Portal
    'Assigned Work Orders': 'नेमलेले कामाचे आदेश',
    'In Progress': 'प्रगतीपथावर',
    'SLA At-Risk': 'एसएलए धोक्यात',
    'Disputed / Reopened': 'वादग्रस्त / पुन्हा उघडलेले',
    'All': 'सर्व',
    'Pending Accept': 'स्वीकृती प्रलंबित',
    'Disputed': 'वादग्रस्त',
    'Resolved': 'निराकरण झालेले',
    'Search': 'शोधा',
    'Refresh': 'ताजे करा',
    'Work Order / Ticket': 'कामाचा आदेश / तक्रार',
    'Category & Summary': 'प्रकार व सारांश',
    'Location': 'ठिकाण',
    'Priority': 'प्राधान्य',
    'SLA Countdown': 'एसएलए उर्वरित वेळ',
    'Dispute Status': 'वाद स्थिती',
    'Status': 'स्थिती',
    'Actions': 'कारवाया',
    'Accept Work Order': 'कामाचा आदेश स्वीकारा',
    'Mark In Progress': 'प्रगतीपथावर चिन्हांकित करा',
    'Upload After-Photo & Resolve': 'नंतरचा फोटो अपलोड करा व पूर्ण करा',
    'Inspect': 'तपासा',
    'AI-generated, unverified': 'एआय-निर्मित, अपडताळित',
    'AI check (unverified)': 'एआय तपासणी (अपडताळित)',
    'After photo': 'कामानंतरचा फोटो',
    'Before photo': 'कामापूर्वीचा फोटो',
    'Resolution notes': 'निराकरण नोंद',
    'Submit resolution': 'निराकरण सबमिट करा',
    'No work orders match the current filter': 'सध्याच्या फिल्टरशी जुळणारे कोणतेही कामाचे आदेश नाहीत',
    'Department contact email': 'विभाग संपर्क ईमेल',
    'Update department email': 'विभाग ईमेल अद्ययावत करा',
    'Jurisdiction': 'कार्यक्षेत्र',
    'Webhook target': 'वेबहुक लक्ष्य',
    'Channel': 'चॅनेल',

    // Status labels
    'OPEN': 'उघडे',
    'PENDING': 'प्रलंबित',
    'ASSIGNED': 'नेमलेले',
    'ACCEPTED': 'स्वीकारलेले',
    'IN_PROGRESS': 'प्रगतीपथावर',
    'COMPLETED': 'पूर्ण',
    'RESOLVED': 'निराकरण झाले',
    'DISPUTED': 'वादग्रस्त',
    'REOPENED': 'पुन्हा उघडलेले',
    'CRITICAL': 'अतितातडीचे',
    'HIGH': 'उच्च',
    'MEDIUM': 'मध्यम',
    'LOW': 'कमी',

    // Actors
    'AI_SYSTEM': 'एआय प्रणाली',
    'HUMAN': 'अधिकारी',
    'CITIZEN': 'नागरिक',
    'DEPARTMENT': 'विभाग',
    'SYSTEM': 'सिस्टम',

    // Command Centre Phase 2
    'Retry': 'पुन्हा प्रयत्न करा',
    'AI estimate': 'एआय अंदाज',
    'Pending Human Review': 'मानवी पुनरावलोकन प्रलंबित',
    'SLA At-Risk / Breached': 'एसएलए धोक्यात / भंग',
    'Active Duplicate Clusters': 'सक्रिय समान तक्रार गट',
    'SLA Compliance by Department': 'विभागानुसार एसएलए पालन',
    'Live Activity Feed': 'थेट कार्यप्रवाह नोंद',
    'Quick Navigation': 'त्वरित मार्गक्रमण',
    'Restricted': 'प्रतिबंधित',
    'Low confidence': 'कमी विश्वासार्हता',
    'SLA Alerts': 'एसएलए सूचना',
    'Duplicates': 'समान गट',
    'Ticket ID': 'तक्रार क्रमांक',
    'AI Summary': 'एआय सारांश',
    'Sentiment': 'भावना',
    'Confidence': 'विश्वासार्हता',
    'Policy Gate Rule': 'धोरण नियम',
    'Duplicate Group': 'समान गट',
    'SLA / Alert': 'एसएलए / सूचना',
    'Confidence Breakdown': 'विश्वासार्हता विश्लेषण',
    'Restricted Case': 'प्रतिबंधित प्रकरण',
    'Select a case to inspect': 'तपासणीसाठी प्रकरण निवडा',
    'Citizen Issue': 'नागरिकाची तक्रार',
    'Policy Gate Panel': 'धोरण गेट पॅनेल',
    'RAG Case Memory Evidence': 'संदर्भ प्रकरण पुरावे',
    'Supporting evidence only — historical precedents provide context and never constitute an autonomous decision.': 'केवळ सहाय्यक पुरावा — ऐतिहासिक संदर्भ स्वायत्त निर्णय नाहीत.',
    'Before / After Photos & AI Verification': 'पूर्वीचे / नंतरचे फोटो व एआय तपासणी',
    'Case Timeline': 'प्रकरण वेळापत्रक',
    'Accept AI': 'एआय शिफारस स्वीकारा',
    'Reroute Department': 'विभाग बदला',
    'Request Info': 'माहिती मागवा',
    'Resolve': 'निराकरण करा',
    'Escalate': 'वरिष्ठांकडे पाठवा',
    'Reveal Identity': 'ओळख उघड करा',
    'Master Incidents': 'मुख्य घटना गट',
    'Linked Citizen Tickets': 'जोडलेल्या नागरिक तक्रारी',
    'Notify All Members': 'सर्व सदस्यांना कळवा',
    'Split / Unlink': 'गटातून वेगळे करा',
    'Nanded District GIS Hotspot Map': 'नांदेड जिल्हा जीआयएस नकाशा',
    'Run Predictive Scan Now': 'एसएलए अंदाज स्कॅन चालवा',
    'Empirical SLA Baselines': 'ऐतिहासिक एसएलए आधाररेषा',
    'Active Breach Risk Queue': 'संभाव्य भंग जोखीम रांग',
    'Pre-breach Escalation Alerts': 'भंगपूर्व इशारा सूचना',
    'Bottleneck Insights': 'अडथळा विश्लेषण',
    'Acknowledge': 'मान्य करा',
    'Snooze': 'पुढे ढकला',
    'Dismiss': 'नाकारा',
    'Tool Calls Ledger': 'साधन वापर नोंदवही',
    'Approval Requests': 'मंजुरी विनंत्या',
    'Webhook Outbox': 'वेबहुक आउटबॉक्स',
    'Webhook Targets': 'वेबहुक लक्ष्ये',
    'Channel Console': 'संदेश चॅनेल कन्सोल',
    'Approve': 'मंजूर करा',
    'Reject': 'नाकारा',
    'Replay': 'पुन्हा पाठवा',
    'Add Webhook Target': 'नवीन वेबहुक लक्ष्य जोडा',
    'Add New Department': 'नवीन विभाग जोडा',
    'Change Dept Email': 'विभाग ईमेल बदला',
    'Department Directory': 'विभाग निर्देशिका',
    'Category Master': 'प्रकार मास्टर तक्ता',
    'Grievance History': 'ऐतिहासिक तक्रारी',
    'Data Assets': 'डेटा मालमत्ता',
    'Immutable Audit Log': 'अपरिवर्तनीय लेखापरीक्षण नोंद',
    'Langfuse Traces Directory': 'लँगफ्यूज ट्रेस निर्देशिका',
    'Open in Langfuse': 'लँगफ्यूजमध्ये उघडा',
    'View Fallback Span Tree': 'स्थानिक स्पॅन ट्री पहा',
    'Policy Thresholds': 'धोरण मर्यादा',
    'Hard Safety Rules': 'कठोर सुरक्षा नियम',
    'Live Policy Simulator': 'थेट धोरण सिम्युलेटर',
    'Evaluate Ticket': 'तक्रार तपासा',
    'Save Policy Config': 'धोरण सेटिंग्ज जतन करा',
    'DISTRESSED': 'अस्वस्थ / तातडीचे',
    'NEGATIVE': 'नकारात्मक',
    'NEUTRAL': 'तटस्थ',
    'POSITIVE': 'सकारात्मक',
    'WATCH': 'निरीक्षणाखाली',
    'Sensitive': 'संवेदनशील',
    'Identity-Hiding': 'ओळख लपवलेली',
    'Showing': 'दाखवत आहे',
    'Previous': 'मागील',
    'Next': 'पुढील',
  },
  hi: {
    // Brand & Shell
    'Voice2Fix Command': 'वॉइस2फिक्स कमांड',
    'Command Centre': 'कमांड सेंटर',
    'Department Portal': 'विभाग पोर्टल',
    'Civic Grievance Operations': 'नागरिक शिकायत संचालन',
    'Sign out': 'साइन आउट',
    'Account security': 'खाता सुरक्षा',
    'Theme': 'थीम',
    'Appearance': 'रूप',
    'Light': 'लाइट',
    'Dark': 'डार्क',
    'System': 'सिस्टम',
    'Violet': 'बैंगनी',
    'Ocean': 'सागर',
    'Forest': 'वन',
    'Sunset': 'सूर्यास्त',
    'Collapse sidebar': 'साइडबार छोटा करें',
    'Expand sidebar': 'साइडबार बड़ा करें',
    'Open navigation': 'नेविगेशन खोलें',
    'Close navigation': 'नेविगेशन बंद करें',
    'Live': 'लाइव',
    'Connecting': 'जुड़ रहा है',
    'Offline': 'ऑफ़लाइन',

    // Navigation — Command Centre
    'Overview': 'सारांश',
    'Review Queue': 'समीक्षा कतार',
    'Cases & Evidence': 'मामले और साक्ष्य',
    'Duplicate Groups & Map': 'समान समूह और मानचित्र',
    'Predictive SLA': 'अनुमानित एसएलए',
    'Actions & Outbox': 'कार्रवाई और आउटबॉक्स',
    'Departments & Assets': 'विभाग और डेटा',
    'Audit & Traces': 'ऑडिट और ट्रेस',
    'Policy Config': 'नीति सेटिंग्स',

    // Navigation — Department
    'Department Workspace': 'विभाग कार्यक्षेत्र',
    'Work Orders': 'कार्य आदेश',
    'Department Account & Email': 'विभाग खाता और ईमेल',

    // Roles
    'Admin': 'प्रशासक',
    'Officer': 'अधिकारी',
    'Sensitive Cell': 'संवेदनशील प्रकोष्ठ',
    'Supervisor': 'पर्यवेक्षक',
    'Department Officer': 'विभाग अधिकारी',
    'Citizen': 'नागरिक',

    // Login & Auth
    'Sign in to Voice2Fix': 'वॉइस2फिक्स में साइन इन करें',
    'Voice2Fix': 'वॉइस2फिक्स',
    'Smarter Grievance Management': 'स्मार्ट शिकायत निवारण प्रणाली',
    'Voice2Fix Grievance Operations': 'वॉइस2फिक्स शिकायत संचालन',
    'Policy-gated triage, SLA oversight, and department work-order fulfillment': 'नीति-आधारित छंटाई, एसएलए निगरानी और विभाग कार्य आदेश निष्पादन',
    'Choose your portal and authenticate with your assigned email': 'अपना पोर्टल चुनें और निर्धारित ईमेल से साइन इन करें',
    'Review policy gates, duplicate clusters, and SLA risks': 'नीति गेट, समान समूह और एसएलए जोखिम की समीक्षा करें',
    'Department Officers': 'विभाग अधिकारी',
    'Accept assigned work orders, update field progress, and upload photos': 'आवंटित कार्य आदेश स्वीकार करें, प्रगति अपडेट करें और फ़ोटो अपलोड करें',
    'Forgot password?': 'पासवर्ड भूल गए?',
    'Command Centre Login': 'कमांड सेंटर लॉगिन',
    'Department Officer Login': 'विभाग अधिकारी लॉगिन',
    'Select department': 'विभाग चुनें',
    'Loading departments': 'विभाग लोड हो रहे हैं',
    'Email address': 'ईमेल पता',
    'Password': 'पासवर्ड',
    'Sign in': 'साइन इन करें',
    'Signing in': 'साइन इन हो रहा है',
    'Forgot password': 'पासवर्ड भूल गए',
    'Reset password via Brevo email': 'ब्रेवो ईमेल द्वारा पासवर्ड रीसेट करें',
    'Back to sign in': 'साइन इन पर वापस जाएं',
    'Send reset link': 'रीसेट लिंक भेजें',
    'Reset token / verification code': 'रीसेट टोकन / सत्यापन कोड',
    'New password': 'नया पासवर्ड',
    'Confirm new password': 'नए पासवर्ड की पुष्टि करें',
    'Confirm password reset': 'पासवर्ड रीसेट की पुष्टि करें',
    'Change Email': 'ईमेल बदलें',
    'Reset Password': 'पासवर्ड रीसेट करें',
    'New email address': 'नया ईमेल पता',
    'Current password': 'वर्तमान पासवर्ड',
    'Update email & send verification': 'ईमेल अपडेट करें और सत्यापन भेजें',
    'Send reset email': 'रीसेट ईमेल भेजें',
    'Cancel': 'रद्द करें',
    'Close': 'बंद करें',
    'Save changes': 'परिवर्तन सहेजें',

    // Department Portal
    'Assigned Work Orders': 'आवंटित कार्य आदेश',
    'In Progress': 'प्रगति पर',
    'SLA At-Risk': 'एसएलए जोखिम पर',
    'Disputed / Reopened': 'विवादित / पुनः खोले गए',
    'All': 'सभी',
    'Pending Accept': 'स्वीकृति लंबित',
    'Disputed': 'विवादित',
    'Resolved': 'समाधान हो गया',
    'Search': 'खोजें',
    'Refresh': 'रीफ्रेश करें',
    'Work Order / Ticket': 'कार्य आदेश / शिकायत',
    'Category & Summary': 'श्रेणी और सारांश',
    'Location': 'स्थान',
    'Priority': 'प्राथमिकता',
    'SLA Countdown': 'एसएलए शेष समय',
    'Dispute Status': 'विवाद स्थिति',
    'Status': 'स्थिति',
    'Actions': 'कार्रवाई',
    'Accept Work Order': 'कार्य आदेश स्वीकार करें',
    'Mark In Progress': 'प्रगति पर चिह्नित करें',
    'Upload After-Photo & Resolve': 'बाद की फ़ोटो अपलोड करें और हल करें',
    'Inspect': 'निरीक्षण करें',
    'AI-generated, unverified': 'एआई-जनित, असत्यापित',
    'AI check (unverified)': 'एआई जांच (असत्यापित)',
    'After photo': 'कार्य के बाद की फ़ोटो',
    'Before photo': 'कार्य से पहले की फ़ोटो',
    'Resolution notes': 'समाधान विवरण',
    'Submit resolution': 'समाधान सबमिट करें',
    'No work orders match the current filter': 'वर्तमान फ़िल्टर से कोई कार्य आदेश मेल नहीं खाता',
    'Department contact email': 'विभाग संपर्क ईमेल',
    'Update department email': 'विभाग ईमेल अपडेट करें',
    'Jurisdiction': 'अधिकार क्षेत्र',
    'Webhook target': 'वेबहुक लक्ष्य',
    'Channel': 'चैनल',

    // Status labels
    'OPEN': 'खुला',
    'PENDING': 'लंबित',
    'ASSIGNED': 'आवंटित',
    'ACCEPTED': 'स्वीकृत',
    'IN_PROGRESS': 'प्रगति पर',
    'COMPLETED': 'पूर्ण',
    'RESOLVED': 'समाधान हो गया',
    'DISPUTED': 'विवादित',
    'REOPENED': 'पुनः खोला गया',
    'CRITICAL': 'अति गंभीर',
    'HIGH': 'उच्च',
    'MEDIUM': 'मध्यम',
    'LOW': 'कम',

    // Actors
    'AI_SYSTEM': 'एआई प्रणाली',
    'HUMAN': 'अधिकारी',
    'CITIZEN': 'नागरिक',
    'DEPARTMENT': 'विभाग',
    'SYSTEM': 'सिस्टम',

    // Command Centre Phase 2
    'Retry': 'पुनः प्रयास करें',
    'AI estimate': 'एआई अनुमान',
    'Pending Human Review': 'मानव समीक्षा लंबित',
    'SLA At-Risk / Breached': 'एसएलए जोखिम / उल्लंघन',
    'Active Duplicate Clusters': 'सक्रिय समान शिकायत समूह',
    'SLA Compliance by Department': 'विभाग के अनुसार एसएलए अनुपालन',
    'Live Activity Feed': 'लाइव गतिविधि फ़ीड',
    'Quick Navigation': 'त्वरित नेविगेशन',
    'Restricted': 'प्रतिबंधित',
    'Low confidence': 'कम विश्वास',
    'SLA Alerts': 'एसएलए अलर्ट',
    'Duplicates': 'समान समूह',
    'Ticket ID': 'शिकायत आईडी',
    'AI Summary': 'एआई सारांश',
    'Sentiment': 'भावना',
    'Confidence': 'विश्वास स्तर',
    'Policy Gate Rule': 'नीति नियम',
    'Duplicate Group': 'समान समूह',
    'SLA / Alert': 'एसएलए / अलर्ट',
    'Confidence Breakdown': 'विश्वास विश्लेषण',
    'Restricted Case': 'प्रतिबंधित मामला',
    'Select a case to inspect': 'निरीक्षण के लिए मामला चुनें',
    'Citizen Issue': 'नागरिक की समस्या',
    'Policy Gate Panel': 'नीति गेट पैनल',
    'RAG Case Memory Evidence': 'संदर्भ मामले के साक्ष्य',
    'Supporting evidence only — historical precedents provide context and never constitute an autonomous decision.': 'केवल सहायक साक्ष्य — ऐतिहासिक उदाहरण स्वायत्त निर्णय नहीं हैं।',
    'Before / After Photos & AI Verification': 'पहले / बाद की फ़ोटो और एआई सत्यापन',
    'Case Timeline': 'मामले की समयरेखा',
    'Accept AI': 'एआई अनुशंसा स्वीकार करें',
    'Reroute Department': 'विभाग बदलें',
    'Request Info': 'जानकारी मांगें',
    'Resolve': 'समाधान करें',
    'Escalate': 'आगे बढ़ाएं',
    'Reveal Identity': 'पहचान उजागर करें',
    'Master Incidents': 'मुख्य घटना समूह',
    'Linked Citizen Tickets': 'जुड़े नागरिक टिकट',
    'Notify All Members': 'सभी सदस्यों को सूचित करें',
    'Split / Unlink': 'समूह से अलग करें',
    'Nanded District GIS Hotspot Map': 'नांदेड़ जिला जीआईएस हॉटस्पॉट मानचित्र',
    'Run Predictive Scan Now': 'अनुमानित स्कैन अभी चलाएं',
    'Empirical SLA Baselines': 'ऐतिहासिक एसएलए आधाररेखा',
    'Active Breach Risk Queue': 'सक्रिय उल्लंघन जोखिम कतार',
    'Pre-breach Escalation Alerts': 'उल्लंघन-पूर्व चेतावनी अलर्ट',
    'Bottleneck Insights': 'अड़चन विश्लेषण',
    'Acknowledge': 'स्वीकार करें',
    'Snooze': 'टालें',
    'Dismiss': 'खारिज करें',
    'Tool Calls Ledger': 'टूल कॉल खाता',
    'Approval Requests': 'अनुमोदन अनुरोध',
    'Webhook Outbox': 'वेबहुक आउटबॉक्स',
    'Webhook Targets': 'वेबहुक लक्ष्य',
    'Channel Console': 'चैनल कंसोल',
    'Approve': 'स्वीकृत करें',
    'Reject': 'अस्वीकार करें',
    'Replay': 'पुनः भेजें',
    'Add Webhook Target': 'वेबहुक लक्ष्य जोड़ें',
    'Add New Department': 'नया विभाग जोड़ें',
    'Change Dept Email': 'विभाग ईमेल बदलें',
    'Department Directory': 'विभाग निर्देशिका',
    'Category Master': 'श्रेणी मास्टर',
    'Grievance History': 'शिकायत इतिहास',
    'Data Assets': 'डेटा संपत्तियां',
    'Immutable Audit Log': 'अपरिवर्तनीय ऑडिट लॉग',
    'Langfuse Traces Directory': 'लैंगफ़्यूज़ ट्रेस निर्देशिका',
    'Open in Langfuse': 'लैंगफ़्यूज़ में खोलें',
    'View Fallback Span Tree': 'स्थानीय स्पैन ट्री देखें',
    'Policy Thresholds': 'नीति सीमाएं',
    'Hard Safety Rules': 'कठोर सुरक्षा नियम',
    'Live Policy Simulator': 'लाइव नीति सिम्युलेटर',
    'Evaluate Ticket': 'टिकट का मूल्यांकन करें',
    'Save Policy Config': 'नीति सेटिंग्स सहेजें',
    'DISTRESSED': 'व्यथित / गंभीर',
    'NEGATIVE': 'नकारात्मक',
    'NEUTRAL': 'तटस्थ',
    'POSITIVE': 'सकारात्मक',
    'WATCH': 'निगरानी में',
    'Sensitive': 'संवेदनशील',
    'Identity-Hiding': 'पहचान गुप्त',
    'Showing': 'दिखाया जा रहा है',
    'Previous': 'पिछला',
    'Next': 'अगला',
  },
};

function readInitialLang(): Lang {
  if (typeof window === 'undefined') return 'en';
  const stored = window.localStorage.getItem(LANG_STORAGE_KEY);
  if (stored === 'en' || stored === 'mr' || stored === 'hi') return stored;
  return 'en';
}

interface TranslatorContextValue {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (text: string) => string;
  translateTexts: (texts: string[], targetLang?: Lang) => Promise<Record<string, string>>;
  enqueueTranslation: (text: string) => void;
  getCachedTranslation: (text: string, targetLang?: Lang) => string;
  isTranslating: boolean;
  cacheVersion: number;
}

const TranslatorContext = createContext<TranslatorContextValue | null>(null);

export const TranslatorProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [lang, setLangState] = useState<Lang>(readInitialLang);
  const [isTranslating, setIsTranslating] = useState(false);
  const [cacheVersion, setCacheVersion] = useState(0);

  const cacheRef = useRef<Map<string, string>>(new Map());
  const failedUntilRef = useRef<Map<string, number>>(new Map());
  const inFlightRef = useRef<Set<string>>(new Set());
  const queueRef = useRef<Map<Lang, Set<string>>>(new Map());
  const flushTimerRef = useRef<number | null>(null);

  useEffect(() => {
    const root = document.documentElement;
    root.lang = lang;
    root.dataset.lang = lang;
    try {
      window.localStorage.setItem(LANG_STORAGE_KEY, lang);
    } catch {
      // ignore storage failure
    }
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
  }, []);

  const lookupStatic = useCallback((text: string, targetLang: Lang): string | null => {
    if (!text) return text;
    if (targetLang === 'en') {
      return DEVANAGARI_REGEX.test(text) ? null : text;
    }
    const hit = STATIC_TRANSLATIONS[targetLang]?.[text];
    if (hit !== undefined) return hit;

    // Skip untranslatable identifiers, system codes, emails, URLs, and numeric metrics
    if (
      /^(GRV|DRF|INC|WO|AUD|CALL|APR|SPN|ALR|RSK|POL|EVT|NTF|NL|INB|BOT|REC|USR|WT)-/i.test(text) ||
      /^[CDR]-?\d{1,4}$/.test(text) ||
      /^P-(AUTO|ROUTE)$/i.test(text) ||
      /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(text) ||
      /^https?:\/\//i.test(text) ||
      /^[\d\s.,:%/+×-]+(d|h|m)?$/i.test(text)
    ) {
      return text;
    }
    return null;
  }, []);

  const translateTexts = useCallback(
    async (texts: string[], targetLang: Lang = lang): Promise<Record<string, string>> => {
      const unique = Array.from(new Set(texts.map((x) => x.trim()).filter(Boolean)));
      const result: Record<string, string> = {};
      const missing: string[] = [];
      const now = Date.now();

      for (const item of unique) {
        const staticHit = lookupStatic(item, targetLang);
        if (staticHit !== null) {
          result[item] = staticHit;
          continue;
        }
        const cacheKey = `${targetLang}::${item}`;
        const cached = cacheRef.current.get(cacheKey);
        if (cached !== undefined) {
          result[item] = cached;
          continue;
        }
        const retryAt = failedUntilRef.current.get(cacheKey) ?? 0;
        if (now < retryAt) {
          result[item] = item;
          continue;
        }
        missing.push(item);
      }

      if (missing.length === 0) return result;

      // Batch into chunks of 35 items to keep GoogleTranslator payloads compact
      const CHUNK_SIZE = 35;
      setIsTranslating(true);
      try {
        for (let i = 0; i < missing.length; i += CHUNK_SIZE) {
          const chunk = missing.slice(i, i + CHUNK_SIZE);
          chunk.forEach((txt) => inFlightRef.current.add(`${targetLang}::${txt}`));
          try {
            const { data } = await apiClient.post<TranslateResponse>('/translate', {
              texts: chunk,
              target_lang: targetLang,
              source_lang: 'auto',
            });

            let mapped: Record<string, string> = {};
            if (Array.isArray(data?.translations)) {
              const translationsArr = data.translations;
              chunk.forEach((src, idx) => {
                const tr = translationsArr[idx];
                mapped[src] = typeof tr === 'string' && tr.trim() ? tr : src;
              });
            } else if (data?.translations && typeof data.translations === 'object') {
              mapped = data.translations as Record<string, string>;
            } else if (Array.isArray(data?.translated_texts)) {
              const translatedArr = data.translated_texts;
              chunk.forEach((src, idx) => {
                const tr = translatedArr[idx];
                mapped[src] = typeof tr === 'string' && tr.trim() ? tr : src;
              });
            } else if (Array.isArray(data?.items)) {
              const itemsArr = data.items;
              chunk.forEach((src, idx) => {
                const row = itemsArr[idx];
                const tr = row?.translated ?? row?.text;
                mapped[src] = typeof tr === 'string' && tr.trim() ? tr : src;
              });
            }

            chunk.forEach((src) => {
              const cacheKey = `${targetLang}::${src}`;
              const val = mapped[src] && mapped[src].trim() ? mapped[src] : src;
              cacheRef.current.set(cacheKey, val);
              result[src] = val;
            });
          } catch {
            const retryTime = Date.now() + 20_000;
            chunk.forEach((src) => {
              failedUntilRef.current.set(`${targetLang}::${src}`, retryTime);
              result[src] = src;
            });
          } finally {
            chunk.forEach((txt) => inFlightRef.current.delete(`${targetLang}::${txt}`));
          }
        }
        setCacheVersion((v) => v + 1);
      } finally {
        setIsTranslating(false);
      }

      return result;
    },
    [lang, lookupStatic],
  );

  const flushQueue = useCallback(() => {
    flushTimerRef.current = null;
    const entries = Array.from(queueRef.current.entries());
    queueRef.current.clear();

    for (const [targetLang, setItems] of entries) {
      const list = Array.from(setItems);
      if (list.length > 0) {
        void translateTexts(list, targetLang);
      }
    }
  }, [translateTexts]);

  const enqueueTranslation = useCallback(
    (text: string) => {
      const clean = text.trim();
      if (!clean) return;
      if (lookupStatic(clean, lang) !== null) return;

      const cacheKey = `${lang}::${clean}`;
      if (cacheRef.current.has(cacheKey) || inFlightRef.current.has(cacheKey)) return;
      const retryAt = failedUntilRef.current.get(cacheKey) ?? 0;
      if (Date.now() < retryAt) return;

      let langSet = queueRef.current.get(lang);
      if (!langSet) {
        langSet = new Set<string>();
        queueRef.current.set(lang, langSet);
      }
      langSet.add(clean);

      if (flushTimerRef.current === null) {
        flushTimerRef.current = window.setTimeout(flushQueue, 25);
      }
    },
    [lang, lookupStatic, flushQueue],
  );

  useEffect(() => {
    return () => {
      if (flushTimerRef.current !== null) {
        window.clearTimeout(flushTimerRef.current);
      }
    };
  }, []);

  const getCachedTranslation = useCallback(
    (text: string, targetLang: Lang = lang): string => {
      if (!text) return text;
      const staticHit = lookupStatic(text, targetLang);
      if (staticHit !== null) return staticHit;
      const cached = cacheRef.current.get(`${targetLang}::${text.trim()}`);
      return cached ?? text;
    },
    [lang, lookupStatic],
  );

  const t = useCallback(
    (text: string): string => getCachedTranslation(text, lang),
    [getCachedTranslation, lang, cacheVersion],
  );

  const value = useMemo<TranslatorContextValue>(
    () => ({
      lang,
      setLang,
      t,
      translateTexts,
      enqueueTranslation,
      getCachedTranslation,
      isTranslating,
      cacheVersion,
    }),
    [
      lang,
      setLang,
      t,
      translateTexts,
      enqueueTranslation,
      getCachedTranslation,
      isTranslating,
      cacheVersion,
    ],
  );

  return <TranslatorContext.Provider value={value}>{children}</TranslatorContext.Provider>;
};

export function useTranslator(): TranslatorContextValue {
  const ctx = useContext(TranslatorContext);
  if (!ctx) {
    throw new Error('useTranslator must be used inside TranslatorProvider');
  }
  return ctx;
}

/**
 * Dynamic translation hook: resolves static strings synchronously and batches
 * uncached strings through POST /api/translate (GoogleTranslator) when lang switches.
 */
export function useTr(text: string): string {
  const { lang, getCachedTranslation, enqueueTranslation, cacheVersion } = useTranslator();

  useEffect(() => {
    if (text) {
      enqueueTranslation(text);
    }
  }, [text, lang, enqueueTranslation]);

  return useMemo(
    () => getCachedTranslation(text, lang),
    [text, lang, getCachedTranslation, cacheVersion],
  );
}

export const Tr: React.FC<{ text: string }> = ({ text }) => {
  const translated = useTr(text);
  return <>{translated}</>;
};
