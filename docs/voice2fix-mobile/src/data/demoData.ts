import type { LangCode } from '../theme/theme';

export type UrgencyLevel = 'low' | 'medium' | 'high';
export type TicketStatus = 'in_progress' | 'received' | 'resolved' | 'with_officer' | 'reopened';
export type ActorType = 'AI_SYSTEM' | 'HUMAN' | 'CITIZEN';

export interface EvidencePhoto {
  id: string;
  uri: string;
  name: string;
  sizeLabel: string;
  captionEn: string;
  captionMr: string;
  captionHi: string;
  detected: string;
  severity: string;
  confidence: number;
  exifStripped: boolean;
}

export interface DraftVersionEntry {
  version: number;
  time: string;
  labelEn: string;
  labelMr: string;
  labelHi: string;
}

export interface DraftData {
  id: string;
  sessionId: string;
  version: number;
  category: string;
  location: string;
  urgency: UrgencyLevel;
  detectedLang: 'मराठी' | 'हिंदी' | 'English';
  descriptionEn: string;
  descriptionOriginal: string;
  missingDetails: string[];
  photos: EvidencePhoto[];
  aiConfidence: number;
  changedFields: ('location' | 'urgency' | 'description' | 'photos')[];
  previousLocation?: string;
  versions: DraftVersionEntry[];
}

export interface ChatMessage {
  id: string;
  sender: 'bot' | 'user' | 'draft';
  kind: 'text' | 'voice' | 'draft';
  text?: Record<LangCode, string>;
  voiceDuration?: string;
  voiceBars?: number[];
  transcript?: string;
  timestamp: string;
}

export interface TimelineStep {
  id: string;
  title: Record<LangCode, string>;
  time: string;
  note: Record<LangCode, string>;
  actor: ActorType;
  state: 'done' | 'current' | 'future';
}

export interface ComplaintTicket {
  id: string;
  draftId: string;
  category: string;
  title: Record<LangCode, string>;
  location: string;
  department: string;
  status: TicketStatus;
  estimate: Record<LangCode, string>;
  restricted: boolean;
  linkedIncidentId?: string;
  urgency: UrgencyLevel;
  proposedFix?: Record<LangCode, string>;
  photos: EvidencePhoto[];
  timeline: TimelineStep[];
}

export interface NotificationItem {
  id: string;
  ticketId: string;
  title: Record<LangCode, string>;
  body: Record<LangCode, string>;
  time: string;
  unread: boolean;
  restricted?: boolean;
}

export const DEMO_PHOTOS: EvidencePhoto[] = [
  {
    id: 'ATT-0311',
    uri: './demo-photos/pothole_day.jpg',
    name: 'pothole_1.jpg',
    sizeLabel: '1.2 MB -> 340 KB',
    captionEn: 'Deep rainwater-filled potholes on asphalt road',
    captionMr: 'रस्त्यावरील खोल खड्डे आणि साचलेले पाणी',
    captionHi: 'सड़क पर गहरे गड्ढे और भरा पानी',
    detected: 'Pothole / damaged surface',
    severity: 'Major (2-wheeler hazard)',
    confidence: 0.93,
    exifStripped: true,
  },
  {
    id: 'ATT-0312',
    uri: './demo-photos/pothole_night.jpg',
    name: 'pothole_night.jpg',
    sizeLabel: '1.8 MB -> 410 KB',
    captionEn: 'Low-visibility pothole under streetlamp at night',
    captionMr: 'रात्रीच्या वेळी दिव्याखाली न दिसणारा खड्डा',
    captionHi: 'रात में स्ट्रीट लाइट के नीचे गहरा गड्ढा',
    detected: 'Pothole / poor night visibility',
    severity: 'High slippage risk',
    confidence: 0.89,
    exifStripped: true,
  },
];

export const WATER_LEAK_PHOTO: EvidencePhoto = {
  id: 'ATT-0315',
  uri: './demo-photos/water_leak.jpg',
  name: 'water_leak_ward5.jpg',
  sizeLabel: '1.4 MB -> 380 KB',
  captionEn: 'Burst municipal pipe near market curb',
  captionMr: 'वॉर्ड ५ मार्केटजवळ फुटलेली पाण्याची पाइपलाइन',
  captionHi: 'वार्ड 5 मार्केट के पास टूटी पानी की पाइपलाइन',
  detected: 'Water pipeline leakage',
  severity: 'Continuous flow',
  confidence: 0.91,
  exifStripped: true,
};

export const INITIAL_DRAFT_V2: DraftData = {
  id: 'DRF-20261110-0042',
  sessionId: 'SES-01JD8K9P2Q',
  version: 2,
  category: 'Roads › Potholes',
  location: 'Vishnupuri, near Gate 2',
  urgency: 'high',
  detectedLang: 'मराठी',
  descriptionOriginal: 'रस्त्यावर खूप खड्डे आहेत, Gate 2 जवळ रात्री दुचाकी घसरत आहेत.',
  descriptionEn: 'There are many deep potholes on the road near Gate 2. Two-wheelers are slipping, especially at night.',
  missingDetails: ['Landmark / ward number', 'Photo (optional)'],
  photos: [DEMO_PHOTOS[0]],
  aiConfidence: 0.91,
  changedFields: [],
  versions: [
    { version: 1, time: '11:02', labelEn: 'Created from voice', labelMr: 'आवाजावरून तयार', labelHi: 'आवाज़ से बना' },
    { version: 2, time: '11:08', labelEn: 'Added night details + photo', labelMr: 'रात्रीचा तपशील + फोटो', labelHi: 'रात का विवरण + फ़ोटो' },
  ],
};

export const MODIFIED_DRAFT_V3: DraftData = {
  ...INITIAL_DRAFT_V2,
  version: 3,
  location: 'Vishnupuri, near Gate 4',
  previousLocation: 'Vishnupuri, near Gate 2',
  descriptionOriginal: 'रस्त्यावर खूप खड्डे आहेत, Gate 4 जवळ रात्री दुचाकी घसरत आहेत.',
  descriptionEn: 'There are many deep potholes on the road near Gate 4. Two-wheelers are slipping, especially at night.',
  missingDetails: ['Ward number (optional)'],
  photos: DEMO_PHOTOS,
  aiConfidence: 0.93,
  changedFields: ['location', 'photos'],
  versions: [
    ...INITIAL_DRAFT_V2.versions,
    { version: 3, time: '11:15', labelEn: 'Location updated to Gate 4 + 2 photos', labelMr: 'ठिकाण Gate 4 केले + २ फोटो', labelHi: 'स्थान Gate 4 किया + 2 फ़ोटो' },
  ],
};

export const INITIAL_CHAT_V2: ChatMessage[] = [
  {
    id: 'm1',
    sender: 'bot',
    kind: 'text',
    timestamp: '11:01',
    text: {
      en: 'Tell me your problem in any language.',
      hi: 'अपनी समस्या किसी भी भाषा में बताइए।',
      mr: 'तुमची समस्या कोणत्याही भाषेत सांगा.',
    },
  },
  {
    id: 'm2',
    sender: 'user',
    kind: 'voice',
    timestamp: '11:02',
    voiceDuration: '0:07',
    voiceBars: [10, 18, 26, 14, 28, 22, 12, 24, 20, 14, 18, 12],
    transcript: 'रस्त्यावर खूप खड्डे आहेत, Vishnupuri Gate 2 जवळ रात्री गाडी घसरते.',
  },
  {
    id: 'm3',
    sender: 'draft',
    kind: 'draft',
    timestamp: '11:08',
  },
];

export const MODIFY_CHAT_TURN: ChatMessage[] = [
  {
    id: 'm3a',
    sender: 'bot',
    kind: 'text',
    timestamp: '11:14',
    text: {
      en: 'What would you like to change?',
      hi: 'आपको क्या बदलना है?',
      mr: 'काय बदल करायचे आहे? (उदा. ठिकाण किंवा तातडी)',
    },
  },
  {
    id: 'm3b',
    sender: 'user',
    kind: 'voice',
    timestamp: '11:14',
    voiceDuration: '0:04',
    voiceBars: [12, 24, 28, 18, 24, 14, 20, 16, 12],
    transcript: 'Location बदला, Gate 2 नाही, Gate 4 आहे.',
  },
  {
    id: 'm3c',
    sender: 'bot',
    kind: 'text',
    timestamp: '11:15',
    text: {
      en: 'Done! I updated the draft location to Gate 4.',
      hi: 'हो गया! मैंने स्थान Gate 4 में अपडेट कर दिया है।',
      mr: 'ठीक आहे! मी मसुदा अपडेट केला.',
    },
  },
];

export const INITIAL_TICKETS: ComplaintTicket[] = [
  {
    id: 'GRV-20261110-0017',
    draftId: 'DRF-20261110-0042',
    category: 'Roads › Potholes',
    title: {
      en: 'Deep potholes near Vishnupuri Gate 4',
      hi: 'विष्णुपुरी गेट 4 के पास गहरे गड्ढे',
      mr: 'विष्णुपुरी गेट 4 जवळ खोल खड्डे',
    },
    location: 'Vishnupuri, near Gate 4',
    department: 'Public Works (PWD)',
    status: 'in_progress',
    estimate: {
      en: '3–7 days (estimate)',
      hi: '3–7 दिन (अनुमानित)',
      mr: '३–७ दिवस (अंदाजे)',
    },
    restricted: false,
    linkedIncidentId: 'INC-20261110-0009',
    urgency: 'high',
    photos: DEMO_PHOTOS,
    timeline: [
      {
        id: 't1',
        title: { en: 'Ticket created', hi: 'शिकायत दर्ज हुई', mr: 'तक्रार नोंदवली' },
        time: '10:15',
        note: { en: 'Confirmed by you (DRF-0042 v3)', hi: 'आप द्वारा पुष्ट (DRF-0042 v3)', mr: 'तुम्ही पुष्टी केली (DRF-0042 v3)' },
        actor: 'CITIZEN',
        state: 'done',
      },
      {
        id: 't2',
        title: { en: 'Assigned to Public Works', hi: 'लोक निर्माण विभाग को सौंपी', mr: 'सार्वजनिक बांधकाम विभागाकडे' },
        time: '10:21',
        note: { en: 'Auto-routed via Category Master · Work order WO-0042', hi: 'श्रेणी मास्टर द्वारा स्वतः भेजा · कार्य आदेश WO-0042', mr: 'Category Master द्वारे नेमणूक · आदेश WO-0042' },
        actor: 'AI_SYSTEM',
        state: 'done',
      },
      {
        id: 't3',
        title: { en: 'Work crew scheduled', hi: 'मरम्मत दल निर्धारित', mr: 'दुरुस्ती पथक नियुक्त' },
        time: '11:05',
        note: { en: 'Field engineer JE-014 accepted inspection', hi: 'क्षेत्रीय अभियंता JE-014 ने निरीक्षण स्वीकार किया', mr: 'अभियंता JE-014 यांनी तपासणी सुरू केली' },
        actor: 'HUMAN',
        state: 'current',
      },
      {
        id: 't4',
        title: { en: 'Resolution check', hi: 'समाधान जांच', mr: 'उपाय तपासणी' },
        time: 'Pending',
        note: { en: 'You will be asked to confirm once fixed', hi: 'सुलझने पर आपसे पुष्टि मांगी जाएगी', mr: 'दुरुस्ती झाल्यावर तुमची पुष्टी घेतली जाईल' },
        actor: 'HUMAN',
        state: 'future',
      },
    ],
  },
  {
    id: 'GRV-20261109-0014',
    draftId: 'DRF-20261109-0031',
    category: 'Water Supply › Pipeline Leakage',
    title: {
      en: 'Main water pipe leak near Ward 5 market',
      hi: 'वार्ड 5 मार्केट के पास मुख्य पानी पाइप रिसाव',
      mr: 'वॉर्ड ५ मार्केटजवळ पाण्याची पाइपलाइन गळती',
    },
    location: 'Ward 5 Market Corner',
    department: 'Water Supply',
    status: 'received',
    estimate: {
      en: '2–5 days (estimate)',
      hi: '2–5 दिन (अनुमानित)',
      mr: '२–५ दिवस (अंदाजे)',
    },
    restricted: false,
    urgency: 'high',
    photos: [WATER_LEAK_PHOTO],
    timeline: [
      {
        id: 'w1',
        title: { en: 'Ticket received', hi: 'शिकायत प्राप्त', mr: 'तक्रार प्राप्त' },
        time: 'Yesterday, 16:40',
        note: { en: 'Queued for morning water crew assignment', hi: 'सुबह की जल टीम के लिए कतार में', mr: 'सकाळच्या पथकाकडे पाठवले' },
        actor: 'AI_SYSTEM',
        state: 'current',
      },
    ],
  },
  {
    id: 'GRV-20261108-0011',
    draftId: 'DRF-20261108-0022',
    category: 'Electricity › Streetlight',
    title: {
      en: 'Unlit streetlight pole at Station Road',
      hi: 'स्टेशन रोड पर खराब स्ट्रीट लाइट',
      mr: 'स्टेशन रोडवर बंद पथदिवा',
    },
    location: 'Station Road, Pole #14',
    department: 'Electrical',
    status: 'resolved',
    estimate: {
      en: 'Resolved yesterday',
      hi: 'कल सुलझाया गया',
      mr: 'काल सोडवले',
    },
    restricted: false,
    urgency: 'medium',
    proposedFix: {
      en: 'Replaced faulty LED driver and tested twilight timer on Pole #14 at Station Road.',
      hi: 'स्टेशन रोड पोल #14 का खराब LED ड्राइवर बदला गया और टाइमर की जांच की गई।',
      mr: 'स्टेशन रोड पोल #१४ चा सदोष LED ड्रायव्हर बदलला आणि दिवा तपासला.',
    },
    photos: [],
    timeline: [
      {
        id: 'e1',
        title: { en: 'Ticket received', hi: 'दर्ज हुई', mr: 'नोंदवली' },
        time: '08 Nov, 19:10',
        note: { en: 'Auto-routed to Electrical', hi: 'विद्युत विभाग को भेजा', mr: 'विद्युत विभागाकडे पाठवले' },
        actor: 'AI_SYSTEM',
        state: 'done',
      },
      {
        id: 'e2',
        title: { en: 'Fix proposed — please confirm', hi: 'समाधान प्रस्तावित — कृपया पुष्टि करें', mr: 'उपाय सुचवला — कृपया पुष्टी करा' },
        time: '09 Nov, 18:30',
        note: { en: 'Officer marked lamp repaired; awaiting your check', hi: 'अधिकारी ने मरम्मत दर्ज की; आपकी पुष्टि बाकी', mr: 'अधिकाऱ्याने दुरुस्ती पूर्ण नोंदवली आहे' },
        actor: 'HUMAN',
        state: 'current',
      },
    ],
  },
  {
    id: 'GRV-20261107-0008',
    draftId: 'DRF-20261107-0019',
    category: 'Safety › Harassment / Ragging',
    title: {
      en: 'Confidential campus safety report',
      hi: 'गोपनीय परिसर सुरक्षा रिपोर्ट',
      mr: 'गोपनीय परिसर सुरक्षा तक्रार',
    },
    location: 'Hostel Block B',
    department: 'Sensitive Cell',
    status: 'with_officer',
    estimate: {
      en: 'Under direct review',
      hi: 'सीधी समीक्षा में',
      mr: 'प्रत्यक्ष तपासणी सुरू',
    },
    restricted: true,
    urgency: 'high',
    photos: [],
    timeline: [
      {
        id: 's1',
        title: { en: 'Assigned to Sensitive Cell', hi: 'संवेदनशील प्रकोष्ठ को सौंपा गया', mr: 'संवेदनशील कक्षाकडे सोपवले' },
        time: '07 Nov, 21:15',
        note: { en: 'Handled by a trained officer. Your identity is protected.', hi: 'प्रशिक्षित अधिकारी इसे देखेंगे। आपकी पहचान सुरक्षित है।', mr: 'प्रशिक्षित अधिकारी हे पाहतील. तुमची ओळख सुरक्षित आहे.' },
        actor: 'HUMAN',
        state: 'current',
      },
    ],
  },
];

export const INITIAL_NOTIFICATIONS: NotificationItem[] = [
  {
    id: 'n1',
    ticketId: 'GRV-20261108-0011',
    title: {
      en: 'GRV-0011: Is it fixed?',
      hi: 'GRV-0011: क्या समस्या सुलझ गई?',
      mr: 'GRV-0011: समस्या सुटली का?',
    },
    body: {
      en: 'Electrical officer proposed resolution on Station Road Pole #14. Tap to confirm or reopen.',
      hi: 'विद्युत अधिकारी ने समाधान प्रस्तावित किया है। पुष्टि या पुनः खोलने के लिए टैप करें।',
      mr: 'विद्युत अधिकाऱ्याने उपाय नोंदवला आहे. पुष्टी करण्यासाठी किंवा पुन्हा उघडण्यासाठी टॅप करा.',
    },
    time: '1h ago',
    unread: true,
  },
  {
    id: 'n2',
    ticketId: 'GRV-20261110-0017',
    title: {
      en: 'GRV-0017 assigned to Public Works',
      hi: 'GRV-0017 लोक निर्माण विभाग को सौंपी गई',
      mr: 'GRV-0017 सार्वजनिक बांधकाम विभागाकडे सोपवली',
    },
    body: {
      en: 'Linked with INC-0009 in Vishnupuri Gate 4. You will continue receiving your own updates.',
      hi: 'INC-0009 से जुड़ी; आपको अपने अलग अपडेट मिलते रहेंगे।',
      mr: 'INC-0009 शी जोडली; तुम्हाला स्वतःचे स्वतंत्र अपडेट्स मिळतील.',
    },
    time: '35m ago',
    unread: true,
  },
  {
    id: 'n3',
    ticketId: 'GRV-20261107-0008',
    title: {
      en: 'You have an update on GRV-20261107-0008',
      hi: 'GRV-20261107-0008 पर आपके लिए अपडेट है',
      mr: 'GRV-20261107-0008 बाबत तुमच्यासाठी अपडेट आहे',
    },
    body: {
      en: 'Handled by a trained officer. Open the app for details.',
      hi: 'प्रशिक्षित अधिकारी इसे देख रहे हैं। विवरण ऐप में पढ़ें।',
      mr: 'प्रशिक्षित अधिकारी हे पाहत आहेत. तपशील अॅपमध्ये पहा.',
    },
    time: 'Yesterday',
    unread: false,
    restricted: true,
  },
];

export const POLISH_SAMPLE = {
  yoursEn: 'Many deep potholes near gate 4, 2 wheelers sliping at night plz fix asap.',
  improvedEn: 'There are multiple deep potholes near Vishnupuri Gate 4 causing two-wheelers to slip at night. Please schedule urgent repair.',
  yoursMr: 'गेट ४ जवळ खूप खड्डे आहेत रात्री गाड्या घसरतात लवकर नीट करा.',
  improvedMr: 'विष्णुपुरी गेट ४ जवळ रस्त्यावर अनेक खोल खड्डे आहेत, त्यामुळे रात्री दुचाकी घसरत आहेत. कृपया तातडीने दुरुस्ती करावी.',
  yoursHi: 'गेट 4 के पास बहुत गड्ढे हैं रात को बाइक फिसलती है जल्दी ठीक करें।',
  improvedHi: 'विष्णुपुरी गेट 4 के पास सड़क पर कई गहरे गड्ढे हैं, जिससे रात में दोपहिया वाहन फिसल रहे हैं। कृपया शीघ्र मरम्मत कराएं।',
};
