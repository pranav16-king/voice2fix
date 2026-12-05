import React, { useMemo, useState } from 'react';
import { SafeAreaView, StatusBar, View } from 'react-native';
import { AppBar } from './src/components/AppBar';
import { BottomNav, type MainTab } from './src/components/BottomNav';
import {
  ConfirmSubmitDialog,
  LanguageSheet,
  ModifySheet,
  PolishCompareSheet,
  WhatsAppModal,
} from './src/components/ModalsAndSheets';
import { WebShowcaseShell, type ShowcaseScenario } from './src/components/WebShowcaseShell';
import {
  DEMO_PHOTOS,
  INITIAL_CHAT_V2,
  INITIAL_DRAFT_V2,
  INITIAL_NOTIFICATIONS,
  INITIAL_TICKETS,
  MODIFIED_DRAFT_V3,
  MODIFY_CHAT_TURN,
  POLISH_SAMPLE,
  WATER_LEAK_PHOTO,
  type ChatMessage,
  type ComplaintTicket,
  type DraftData,
  type NotificationItem,
  type UrgencyLevel,
} from './src/data/demoData';
import { formatStr, getStrings } from './src/i18n/strings';
import { ChatScreen } from './src/screens/ChatScreen';
import { EvidenceScreen } from './src/screens/EvidenceScreen';
import { ManualEditScreen } from './src/screens/ManualEditScreen';
import { MyComplaintsScreen } from './src/screens/MyComplaintsScreen';
import { NotificationsScreen } from './src/screens/NotificationsScreen';
import { ResolutionScreen } from './src/screens/ResolutionScreen';
import { SettingsScreen } from './src/screens/SettingsScreen';
import { TicketDetailScreen } from './src/screens/TicketDetailScreen';
import {
  useTheme,
  type FontScaleOption,
  type LangCode,
  type ThemePref,
} from './src/theme/theme';

type ActiveRoute =
  | { name: 'main'; tab: MainTab }
  | { name: 'manual_edit' }
  | { name: 'evidence' }
  | { name: 'ticket_detail'; ticketId: string }
  | { name: 'resolution'; ticketId: string }
  | { name: 'notifications' };

function readInitialUrlParams() {
  if (typeof window === 'undefined') {
    return {
      screen: 'chat_v2' as ShowcaseScenario,
      theme: 'light' as ThemePref,
      lang: 'mr' as LangCode,
      scale: 1 as FontScaleOption,
      capture: false,
      whatsappModal: false,
    };
  }
  const sp = new URLSearchParams(window.location.search);
  const rawScreen = (sp.get('screen') || 'chat_v2') as string;
  let storedTheme: string | null = null;
  try {
    storedTheme = window.localStorage.getItem('voice2fix_theme');
  } catch {}
  const rawTheme = (sp.get('theme') || storedTheme || 'system') as ThemePref;
  const rawLang = (sp.get('lang') || 'mr') as LangCode;
  const rawScale = Number(sp.get('scale') || '1');
  const scale: FontScaleOption = rawScale === 2 ? 2 : rawScale === 1.3 ? 1.3 : 1;

  return {
    screen: (rawScreen === 'whatsapp_modal' ? 'settings' : rawScreen) as ShowcaseScenario,
    theme: (['light', 'dark', 'system'].includes(rawTheme) ? rawTheme : 'light') as ThemePref,
    lang: (['en', 'hi', 'mr'].includes(rawLang) ? rawLang : 'mr') as LangCode,
    scale,
    capture: sp.get('capture') === '1',
    whatsappModal: rawScreen === 'whatsapp_modal',
  };
}

export default function App() {
  const init = useMemo(() => readInitialUrlParams(), []);

  const [themePref, setThemePref] = useState<ThemePref>(init.theme);
  const [lang, setLang] = useState<LangCode>(init.lang);
  const [scale, setScale] = useState<FontScaleOption>(init.scale);
  const [devicePreset, setDevicePreset] = useState<'360x640' | '360x800' | '390x844' | '430x932'>('360x800');

  const [draft, setDraft] = useState<DraftData>(
    init.screen === 'chat_v2' || init.screen === 'recording' || init.screen === 'modify_sheet'
      ? INITIAL_DRAFT_V2
      : MODIFIED_DRAFT_V3,
  );
  const [draftCancelled, setDraftCancelled] = useState(false);
  const [confirmedTicketId, setConfirmedTicketId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>(
    init.screen === 'chat_v3' || init.screen === 'confirm_dialog'
      ? [...MODIFY_CHAT_TURN, { id: 'm3', sender: 'draft', kind: 'draft', timestamp: '11:15' }]
      : INITIAL_CHAT_V2,
  );

  const [tickets, setTickets] = useState<ComplaintTicket[]>(INITIAL_TICKETS);
  const [notifications, setNotifications] = useState<NotificationItem[]>(INITIAL_NOTIFICATIONS);

  const [route, setRoute] = useState<ActiveRoute>(() => {
    switch (init.screen) {
      case 'manual_edit':
      case 'polish_sheet':
        return { name: 'manual_edit' };
      case 'evidence':
        return { name: 'evidence' };
      case 'complaints':
        return { name: 'main', tab: 'complaints' };
      case 'ticket_detail':
        return { name: 'ticket_detail', ticketId: 'GRV-20261110-0017' };
      case 'resolution':
        return { name: 'resolution', ticketId: 'GRV-20261108-0011' };
      case 'notifications':
        return { name: 'notifications' };
      case 'settings':
        return { name: 'main', tab: 'settings' };
      default:
        return { name: 'main', tab: 'chat' };
    }
  });

  const [modifySheetOpen, setModifySheetOpen] = useState(init.screen === 'modify_sheet');
  const [confirmDialogOpen, setConfirmDialogOpen] = useState(init.screen === 'confirm_dialog');
  const [polishSheetOpen, setPolishSheetOpen] = useState(init.screen === 'polish_sheet');
  const [langSheetOpen, setLangSheetOpen] = useState(false);
  const [whatsAppModalOpen, setWhatsAppModalOpen] = useState(init.whatsappModal);

  const [composerText, setComposerText] = useState('');
  const [isRecording, setIsRecording] = useState(init.screen === 'recording');
  const [isTyping, setIsTyping] = useState(false);
  const [modifyChatMode, setModifyChatMode] = useState(init.screen === 'modify_sheet');
  const [snackbarMessage, setSnackbarMessage] = useState<string | null>(null);

  const { mode, c } = useTheme(themePref);
  const s = useMemo(() => getStrings(lang), [lang]);
  const unreadCount = notifications.filter((n) => n.unread).length;

  // Always derive the active ShowcaseScenario live from current navigation & sheets so Column 3 matches!
  const effectiveScenario: ShowcaseScenario = useMemo(() => {
    if (whatsAppModalOpen) return 'whatsapp_modal';
    if (polishSheetOpen) return 'polish_sheet';
    if (confirmDialogOpen) return 'confirm_dialog';
    if (modifySheetOpen) return 'modify_sheet';
    if (isRecording) return 'recording';
    if (route.name === 'manual_edit') return 'manual_edit';
    if (route.name === 'evidence') return 'evidence';
    if (route.name === 'ticket_detail') return 'ticket_detail';
    if (route.name === 'resolution') return 'resolution';
    if (route.name === 'notifications') return 'notifications';
    if (route.name === 'main' && route.tab === 'complaints') return 'complaints';
    if (route.name === 'main' && route.tab === 'settings') return 'settings';
    return draft.version >= 3 || confirmedTicketId ? 'chat_v3' : 'chat_v2';
  }, [
    whatsAppModalOpen,
    polishSheetOpen,
    confirmDialogOpen,
    modifySheetOpen,
    isRecording,
    route,
    draft.version,
    confirmedTicketId,
  ]);

  const handleChangeTheme = (pref: ThemePref) => {
    setThemePref(pref);
    if (typeof window !== 'undefined') {
      try {
        window.localStorage.setItem('voice2fix_theme', pref);
      } catch {}
    }
    if (typeof document !== 'undefined') {
      const nextMode = pref === 'system' ? mode : pref;
      document.documentElement.dataset.theme = nextMode;
      document.documentElement.style.backgroundColor = nextMode === 'dark' ? '#1B1810' : '#FFFCF3';
    }
  };

  const applyScenario = (sc: ShowcaseScenario) => {
    setModifySheetOpen(false);
    setConfirmDialogOpen(false);
    setPolishSheetOpen(false);
    setLangSheetOpen(false);
    setWhatsAppModalOpen(false);
    setIsRecording(false);
    setIsTyping(false);
    setSnackbarMessage(null);
    setDraftCancelled(false);
    setConfirmedTicketId(null);

    if (sc === 'chat_v2') {
      setDraft(INITIAL_DRAFT_V2);
      setMessages(INITIAL_CHAT_V2);
      setModifyChatMode(false);
      setRoute({ name: 'main', tab: 'chat' });
    } else if (sc === 'chat_v3') {
      setDraft(MODIFIED_DRAFT_V3);
      setMessages([...MODIFY_CHAT_TURN, { id: 'm3', sender: 'draft', kind: 'draft', timestamp: '11:15' }]);
      setModifyChatMode(true);
      setRoute({ name: 'main', tab: 'chat' });
    } else if (sc === 'recording') {
      setDraft(INITIAL_DRAFT_V2);
      setMessages(INITIAL_CHAT_V2);
      setIsRecording(true);
      setRoute({ name: 'main', tab: 'chat' });
    } else if (sc === 'modify_sheet') {
      setDraft(INITIAL_DRAFT_V2);
      setMessages(INITIAL_CHAT_V2);
      setModifySheetOpen(true);
      setRoute({ name: 'main', tab: 'chat' });
    } else if (sc === 'confirm_dialog') {
      setDraft(MODIFIED_DRAFT_V3);
      setMessages([...MODIFY_CHAT_TURN, { id: 'm3', sender: 'draft', kind: 'draft', timestamp: '11:15' }]);
      setConfirmDialogOpen(true);
      setRoute({ name: 'main', tab: 'chat' });
    } else if (sc === 'manual_edit') {
      setDraft(MODIFIED_DRAFT_V3);
      setRoute({ name: 'manual_edit' });
    } else if (sc === 'polish_sheet') {
      setDraft(MODIFIED_DRAFT_V3);
      setRoute({ name: 'manual_edit' });
      setPolishSheetOpen(true);
    } else if (sc === 'evidence') {
      setDraft(MODIFIED_DRAFT_V3);
      setRoute({ name: 'evidence' });
    } else if (sc === 'complaints') {
      setRoute({ name: 'main', tab: 'complaints' });
    } else if (sc === 'ticket_detail') {
      setRoute({ name: 'ticket_detail', ticketId: 'GRV-20261110-0017' });
    } else if (sc === 'resolution') {
      setRoute({ name: 'resolution', ticketId: 'GRV-20261108-0011' });
    } else if (sc === 'notifications') {
      setRoute({ name: 'notifications' });
    } else if (sc === 'settings') {
      setRoute({ name: 'main', tab: 'settings' });
    } else if (sc === 'whatsapp_modal') {
      setRoute({ name: 'main', tab: 'settings' });
      setWhatsAppModalOpen(true);
    }
  };

  const applyChatModification = (userSpokenText: string, isVoice = false) => {
    const newUserMsg: ChatMessage = isVoice
      ? {
          id: `u_${Date.now()}`,
          sender: 'user',
          kind: 'voice',
          voiceDuration: '0:04',
          voiceBars: [12, 24, 28, 18, 24, 14, 20, 16, 12],
          transcript: userSpokenText,
          timestamp: '11:14',
        }
      : {
          id: `u_${Date.now()}`,
          sender: 'user',
          kind: 'text',
          text: { en: userSpokenText, hi: userSpokenText, mr: userSpokenText },
          timestamp: '11:14',
        };

    setMessages((prev) => [...prev.filter((m) => m.kind !== 'draft'), newUserMsg]);
    setIsTyping(true);

    setTimeout(() => {
      setIsTyping(false);
      const replyMsg: ChatMessage = {
        id: `b_${Date.now()}`,
        sender: 'bot',
        kind: 'text',
        timestamp: '11:15',
        text: {
          en: s.chat.draftUpdatedBot,
          hi: s.chat.draftUpdatedBot,
          mr: s.chat.draftUpdatedBot,
        },
      };
      setDraft(MODIFIED_DRAFT_V3);
      setMessages((prev) => [
        ...prev,
        replyMsg,
        { id: `d_${Date.now()}`, sender: 'draft', kind: 'draft', timestamp: '11:15' },
      ]);
      setModifyChatMode(false);
    }, 450);
  };

  const handleConfirmComplaint = () => {
    setConfirmDialogOpen(false);
    const createdId = 'GRV-20261110-0017';
    setConfirmedTicketId(createdId);
    setSnackbarMessage(formatStr(s.chat.submittedSuccess, { id: createdId }));
  };

  const handleChooseChatModify = () => {
    setModifySheetOpen(false);
    setModifyChatMode(true);
    setMessages((prev) => [
      ...prev.filter((m) => m.kind !== 'draft'),
      {
        id: `b_mod_${Date.now()}`,
        sender: 'bot',
        kind: 'text',
        timestamp: '11:14',
        text: {
          en: s.chat.modifyPrompt,
          hi: s.chat.modifyPrompt,
          mr: s.chat.modifyPrompt,
        },
      },
      { id: `d_mod_${Date.now()}`, sender: 'draft', kind: 'draft', timestamp: '11:14' },
    ]);
  };

  const handleAddDemoPhoto = () => {
    setDraft((prev) => {
      if (prev.photos.length >= 5) return prev;
      const next = prev.photos.length === 1 ? DEMO_PHOTOS[1] : WATER_LEAK_PHOTO;
      if (prev.photos.some((p) => p.id === next.id)) {
        const clone = { ...next, id: `${next.id}_${Date.now()}` };
        return { ...prev, photos: [...prev.photos, clone] };
      }
      return { ...prev, photos: [...prev.photos, next] };
    });
  };

  const handleRemovePhoto = (photoId: string) => {
    setDraft((prev) => ({
      ...prev,
      photos: prev.photos.filter((p) => p.id !== photoId),
    }));
  };

  const renderMobileScreen = () => {
    if (route.name === 'manual_edit') {
      return (
        <ManualEditScreen
          draft={draft}
          c={c}
          mode={mode}
          lang={lang}
          scale={scale}
          s={s}
          onBack={() => setRoute({ name: 'main', tab: 'chat' })}
          onOpenLang={() => setLangSheetOpen(true)}
          onOpenEvidence={() => setRoute({ name: 'evidence' })}
          onOpenPolish={() => setPolishSheetOpen(true)}
          onSave={(patch) => {
            const locChanged = patch.location !== draft.location;
            setDraft((prev) => ({
              ...prev,
              category: patch.category,
              location: patch.location,
              urgency: patch.urgency,
              descriptionEn: lang === 'en' ? patch.description : prev.descriptionEn,
              descriptionOriginal: lang !== 'en' ? patch.description : prev.descriptionOriginal,
              version: prev.version + 1,
              changedFields: locChanged ? ['location'] : prev.changedFields,
            }));
            setSnackbarMessage('Draft updated');
            setRoute({ name: 'main', tab: 'chat' });
          }}
        />
      );
    }

    if (route.name === 'evidence') {
      return (
        <EvidenceScreen
          draft={draft}
          c={c}
          mode={mode}
          lang={lang}
          scale={scale}
          s={s}
          onBack={() => setRoute({ name: 'main', tab: 'chat' })}
          onOpenLang={() => setLangSheetOpen(true)}
          onAddDemoPhoto={handleAddDemoPhoto}
          onRemovePhoto={handleRemovePhoto}
        />
      );
    }

    if (route.name === 'ticket_detail') {
      const ticket = tickets.find((t) => t.id === route.ticketId) || tickets[0];
      return (
        <TicketDetailScreen
          ticket={ticket}
          c={c}
          mode={mode}
          lang={lang}
          scale={scale}
          s={s}
          onBack={() => setRoute({ name: 'main', tab: 'complaints' })}
          onOpenLang={() => setLangSheetOpen(true)}
          onReviewResolution={() => setRoute({ name: 'resolution', ticketId: ticket.id })}
          onOpenEvidence={() => setRoute({ name: 'evidence' })}
        />
      );
    }

    if (route.name === 'resolution') {
      const ticket = tickets.find((t) => t.id === route.ticketId) || tickets[2];
      return (
        <ResolutionScreen
          ticket={ticket}
          c={c}
          lang={lang}
          scale={scale}
          s={s}
          onBack={() => setRoute({ name: 'ticket_detail', ticketId: ticket.id })}
          onOpenLang={() => setLangSheetOpen(true)}
          onConfirmFixed={(id) => {
            setTickets((prev) => prev.map((t) => (t.id === id ? { ...t, status: 'resolved' } : t)));
          }}
          onReopenTicket={(id) => {
            setTickets((prev) => prev.map((t) => (t.id === id ? { ...t, status: 'reopened' } : t)));
          }}
        />
      );
    }

    if (route.name === 'notifications') {
      return (
        <NotificationsScreen
          items={notifications}
          c={c}
          lang={lang}
          scale={scale}
          s={s}
          onBack={() => setRoute({ name: 'main', tab: 'chat' })}
          onOpenLang={() => setLangSheetOpen(true)}
          onMarkAllRead={() => setNotifications((prev) => prev.map((n) => ({ ...n, unread: false })))}
          onSelectNotification={(item) => {
            setNotifications((prev) => prev.map((n) => (n.id === item.id ? { ...n, unread: false } : n)));
            setRoute({ name: 'ticket_detail', ticketId: item.ticketId });
          }}
        />
      );
    }

    // Main 3-tab experience (Chat · My complaints · Settings)
    const activeTab = route.tab;
    const appBarTitle =
      activeTab === 'chat'
        ? s.appName
        : activeTab === 'complaints'
          ? s.nav.complaints
          : s.settings.title;

    return (
      <View style={{ flex: 1, minHeight: 0, backgroundColor: c.bg }}>
        <AppBar
          title={appBarTitle}
          lang={lang}
          langChipLabel={s.langChip}
          scale={scale}
          c={c}
          onOpenLang={() => setLangSheetOpen(true)}
          onOpenNotifications={
            activeTab !== 'settings' ? () => setRoute({ name: 'notifications' }) : undefined
          }
          unreadCount={unreadCount}
        />

        <View style={{ flex: 1, minHeight: 0 }}>
          {activeTab === 'chat' ? (
            <ChatScreen
              messages={messages}
              draft={draft}
              draftCancelled={draftCancelled}
              confirmedTicketId={confirmedTicketId}
              isTyping={isTyping}
              isRecording={isRecording}
              composerText={composerText}
              modifyChatMode={modifyChatMode}
              snackbarMessage={snackbarMessage}
              c={c}
              mode={mode}
              lang={lang}
              scale={scale}
              s={s}
              onChangeComposerText={setComposerText}
              onSendText={() => {
                if (!composerText.trim()) return;
                const txt = composerText.trim();
                setComposerText('');
                applyChatModification(txt, false);
              }}
              onStartRecording={() => setIsRecording(true)}
              onCancelRecording={() => setIsRecording(false)}
              onStopRecording={() => {
                setIsRecording(false);
                applyChatModification('Location बदला, Gate 2 नाही, Gate 4 आहे.', true);
              }}
              onOpenEvidence={() => setRoute({ name: 'evidence' })}
              onConfirmPress={() => setConfirmDialogOpen(true)}
              onModifyPress={() => setModifySheetOpen(true)}
              onCancelDraft={() => setDraftCancelled(true)}
              onRestartDraft={() => {
                setDraftCancelled(false);
                setDraft(INITIAL_DRAFT_V2);
                setMessages(INITIAL_CHAT_V2);
                setConfirmedTicketId(null);
                setSnackbarMessage(null);
              }}
              onRemovePhoto={handleRemovePhoto}
              onFillMissing={(chipLabel) => setComposerText(`${chipLabel}: `)}
              onFixTranscript={() => setRoute({ name: 'manual_edit' })}
              onSimulateModifyVoice={() =>
                applyChatModification('Location बदला, Gate 2 नाही, Gate 4 आहे.', true)
              }
              onTrackTicket={() => setRoute({ name: 'ticket_detail', ticketId: 'GRV-20261110-0017' })}
            />
          ) : null}

          {activeTab === 'complaints' ? (
            <MyComplaintsScreen
              tickets={tickets}
              c={c}
              lang={lang}
              scale={scale}
              s={s}
              onSelectTicket={(ticket) => setRoute({ name: 'ticket_detail', ticketId: ticket.id })}
              onReviewResolution={(ticket) => setRoute({ name: 'resolution', ticketId: ticket.id })}
              onStartComplaint={() => setRoute({ name: 'main', tab: 'chat' })}
            />
          ) : null}

          {activeTab === 'settings' ? (
            <SettingsScreen
              themePref={themePref}
              onChangeTheme={handleChangeTheme}
              lang={lang}
              onChangeLang={setLang}
              scale={scale}
              onChangeScale={setScale}
              onOpenWhatsAppModal={() => setWhatsAppModalOpen(true)}
              c={c}
              s={s}
            />
          ) : null}
        </View>

        <BottomNav
          activeTab={activeTab}
          onSelectTab={(tab) => setRoute({ name: 'main', tab })}
          labels={s.nav}
          c={c}
          lang={lang}
          scale={scale}
        />
      </View>
    );
  };

  return (
    <SafeAreaView
      style={{
        flex: 1,
        backgroundColor: c.bg,
        ...(typeof window !== 'undefined' && (init.capture || window.innerWidth <= 640)
          ? ({ height: '100vh', maxHeight: '100vh', overflow: 'hidden' } as any)
          : { minHeight: '100vh' as any }),
      }}
    >
      <StatusBar barStyle={mode === 'dark' ? 'light-content' : 'dark-content'} backgroundColor={c.surface} />
      <WebShowcaseShell
        c={c}
        mode={mode}
        themePref={themePref}
        lang={lang}
        scale={scale}
        scenario={effectiveScenario}
        devicePreset={devicePreset}
        isCaptureMode={init.capture}
        draft={draftCancelled ? null : draft}
        confirmedTicketId={confirmedTicketId}
        activeTicket={
          tickets.find((t) =>
            route.name === 'ticket_detail' || route.name === 'resolution'
              ? t.id === route.ticketId
              : false,
          ) || tickets[0]
        }
        onSelectScenario={applyScenario}
        onSelectDevice={setDevicePreset}
        onChangeTheme={handleChangeTheme}
        onChangeLang={setLang}
        onChangeScale={setScale}
      >
        <View style={{ flex: 1, minHeight: 0, position: 'relative', backgroundColor: c.bg }}>
          {renderMobileScreen()}

          <ModifySheet
            visible={modifySheetOpen}
            c={c}
            mode={mode}
            lang={lang}
            scale={scale}
            s={s}
            onClose={() => setModifySheetOpen(false)}
            onChooseChat={handleChooseChatModify}
            onChooseManual={() => {
              setModifySheetOpen(false);
              setRoute({ name: 'manual_edit' });
            }}
          />

          <ConfirmSubmitDialog
            visible={confirmDialogOpen}
            draft={draft}
            c={c}
            mode={mode}
            lang={lang}
            scale={scale}
            s={s}
            onCancel={() => setConfirmDialogOpen(false)}
            onConfirm={handleConfirmComplaint}
          />

          <PolishCompareSheet
            visible={polishSheetOpen}
            yours={lang === 'mr' ? POLISH_SAMPLE.yoursMr : lang === 'hi' ? POLISH_SAMPLE.yoursHi : POLISH_SAMPLE.yoursEn}
            improved={
              lang === 'mr' ? POLISH_SAMPLE.improvedMr : lang === 'hi' ? POLISH_SAMPLE.improvedHi : POLISH_SAMPLE.improvedEn
            }
            c={c}
            mode={mode}
            lang={lang}
            scale={scale}
            s={s}
            onUseImproved={() => {
              setDraft((prev) => ({
                ...prev,
                descriptionEn: POLISH_SAMPLE.improvedEn,
                descriptionOriginal: lang === 'mr' ? POLISH_SAMPLE.improvedMr : POLISH_SAMPLE.improvedHi,
              }));
              setPolishSheetOpen(false);
            }}
            onKeepMine={() => setPolishSheetOpen(false)}
          />

          <LanguageSheet
            visible={langSheetOpen}
            currentLang={lang}
            c={c}
            mode={mode}
            scale={scale}
            onSelect={setLang}
            onClose={() => setLangSheetOpen(false)}
          />

          <WhatsAppModal
            visible={whatsAppModalOpen}
            c={c}
            mode={mode}
            lang={lang}
            scale={scale}
            s={s}
            onClose={() => setWhatsAppModalOpen(false)}
          />
        </View>
      </WebShowcaseShell>
    </SafeAreaView>
  );
}
