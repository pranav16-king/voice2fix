import React, { useState } from 'react';
import { Image, Platform, Pressable, ScrollView, Text, View, useWindowDimensions } from 'react-native';
import { AppIcon, type IconName } from './AppIcon';
import { AIHintChip, StatusBadge, TabularId } from './DesignSystem';
import { INITIAL_TICKETS, type ComplaintTicket, type DraftData } from '../data/demoData';
import type { ColorTokens, FontScaleOption, LangCode, ThemeMode, ThemePref } from '../theme/theme';
import { getTypeStyle, radius } from '../theme/theme';

export type ShowcaseScenario =
  | 'chat_v2'
  | 'chat_v3'
  | 'recording'
  | 'modify_sheet'
  | 'confirm_dialog'
  | 'manual_edit'
  | 'polish_sheet'
  | 'evidence'
  | 'complaints'
  | 'ticket_detail'
  | 'resolution'
  | 'notifications'
  | 'settings'
  | 'whatsapp_modal';

export type ScreenGroup = 'chat' | 'complaints' | 'settings';

export function getScreenGroup(sc: ShowcaseScenario): ScreenGroup {
  if (sc === 'complaints' || sc === 'ticket_detail' || sc === 'resolution' || sc === 'notifications') {
    return 'complaints';
  }
  if (sc === 'settings' || sc === 'whatsapp_modal') {
    return 'settings';
  }
  return 'chat';
}

export interface WebShowcaseShellProps {
  c: ColorTokens;
  mode: ThemeMode;
  themePref: ThemePref;
  lang: LangCode;
  scale: FontScaleOption;
  scenario: ShowcaseScenario;
  devicePreset: '360x640' | '360x800' | '390x844' | '430x932';
  isCaptureMode: boolean;
  draft: DraftData | null;
  confirmedTicketId: string | null;
  activeTicket?: ComplaintTicket;
  onSelectScenario: (sc: ShowcaseScenario) => void;
  onSelectDevice: (d: '360x640' | '360x800' | '390x844' | '430x932') => void;
  onChangeTheme: (t: ThemePref) => void;
  onChangeLang: (l: LangCode) => void;
  onChangeScale: (s: FontScaleOption) => void;
  children: React.ReactNode;
}

const DEVICE_DIMS: Record<'360x640' | '360x800' | '390x844' | '430x932', { w: number; h: number }> = {
  '360x640': { w: 360, h: 640 },
  '360x800': { w: 360, h: 800 },
  '390x844': { w: 390, h: 844 },
  '430x932': { w: 430, h: 932 },
};

const GROUPS: {
  id: ScreenGroup;
  title: string;
  tabNum: string;
  icon: IconName;
  pages: { id: ShowcaseScenario; label: string; short: string; icon: IconName }[];
}[] = [
  {
    id: 'chat',
    tabNum: 'Screen 1',
    title: '1. Chat & Agent 1 Flow',
    icon: 'chat',
    pages: [
      { id: 'chat_v2', label: 'Draft v2', short: 'Voice intake v2', icon: 'chat' },
      { id: 'chat_v3', label: 'Modify v3', short: 'Gate 2 → Gate 4', icon: 'sparkle' },
      { id: 'recording', label: 'Recording', short: '72dp mic ring', icon: 'mic' },
      { id: 'modify_sheet', label: 'Modify Sheet', short: 'Chat vs Manual', icon: 'sliders' },
      { id: 'manual_edit', label: 'Manual Edit', short: '1.5dp border inputs', icon: 'edit' },
      { id: 'polish_sheet', label: 'Polish Text', short: 'Yours vs AI diff', icon: 'sparkle' },
      { id: 'evidence', label: 'Evidence', short: 'EXIF + Versions', icon: 'camera' },
      { id: 'confirm_dialog', label: 'Confirm GRV', short: 'Citizen submit gate', icon: 'check' },
    ],
  },
  {
    id: 'complaints',
    tabNum: 'Screen 2',
    title: '2. Complaints & Fix Flow',
    icon: 'list',
    pages: [
      { id: 'complaints', label: 'All Tickets', short: '4 civic cases', icon: 'list' },
      { id: 'ticket_detail', label: 'Timeline', short: 'Steps + 4:3 photos', icon: 'clock' },
      { id: 'resolution', label: 'Resolution', short: 'Confirm / Reopen', icon: 'check' },
      { id: 'notifications', label: 'Alerts', short: 'Bell + privacy', icon: 'bell' },
    ],
  },
  {
    id: 'settings',
    tabNum: 'Screen 3',
    title: '3. Settings & Safe UI',
    icon: 'settings',
    pages: [
      { id: 'settings', label: 'Theme & Lang', short: 'Light/Dark + 200%', icon: 'sun' },
      { id: 'whatsapp_modal', label: 'WhatsApp', short: 'Sandbox bridge', icon: 'whatsapp' },
    ],
  },
];

const PAGE_DETAIL: Record<
  ShowcaseScenario,
  {
    title: string;
    roleBadge: string;
    summary: string;
    keyFacts: string[];
    related: ShowcaseScenario[];
  }
> = {
  chat_v2: {
    title: 'Voice Intake & Draft v2',
    roleBadge: 'Agent 1 · Extract',
    summary: 'Citizen speaks Marathi/Hindi/English; Agent 1 structures Draft v2 for explicit review.',
    keyFacts: ['0:07 voice transcript + Fix button', '4dp accent stripe on Draft card', 'Only 1 filled CTA: Confirm'],
    related: ['recording', 'modify_sheet', 'evidence', 'confirm_dialog'],
  },
  chat_v3: {
    title: 'Modify via Chat (v2 → v3)',
    roleBadge: 'Agent 1 · Patch',
    summary: 'Voice correction updates Gate 2 → Gate 4 without losing description or photos.',
    keyFacts: ['Changed field highlighted in violet tint', 'Keeps full v1→v2→v3 version history', 'Ready for citizen confirm'],
    related: ['modify_sheet', 'manual_edit', 'evidence', 'confirm_dialog'],
  },
  recording: {
    title: 'Active Voice Recording Bar',
    roleBadge: 'STT · Groq Whisper',
    summary: '72dp stop/send trigger with 4dp yellow accent ring and slide-left cancel.',
    keyFacts: ['Live tabular timer + waveform bars', 'Supports EN / HI / MR auto-detect', 'Typing remains accessible'],
    related: ['chat_v2', 'chat_v3', 'manual_edit', 'evidence'],
  },
  modify_sheet: {
    title: 'Modify Choice Sheet',
    roleBadge: "Hick's Law · 2 Rows",
    summary: 'Asks citizen how to edit: voice/text assistant or direct manual form fields.',
    keyFacts: ['2 choices only (72dp row height)', 'Dark surface3 with zero shadow', 'Dismiss on scrim tap'],
    related: ['chat_v3', 'manual_edit', 'polish_sheet', 'evidence'],
  },
  manual_edit: {
    title: 'Manual Draft Editor',
    roleBadge: '1.5dp borderStrong',
    summary: 'Direct form control for Category, Gate 4 Location, Urgency chips & Evidence.',
    keyFacts: ['Inputs maintain >= 3:1 border contrast', 'Polish Wording opens diff sheet', 'Single primary CTA: Save changes'],
    related: ['polish_sheet', 'evidence', 'modify_sheet', 'confirm_dialog'],
  },
  polish_sheet: {
    title: 'Polish Wording Diff',
    roleBadge: 'Honest AI Check',
    summary: 'Side-by-side comparison showing citizen draft vs grammar-improved draft.',
    keyFacts: ['Preserves exact facts, zero invention', 'Diff card highlights improved text', 'Citizen chooses Use or Keep'],
    related: ['manual_edit', 'chat_v3', 'evidence', 'confirm_dialog'],
  },
  evidence: {
    title: 'Evidence & Version Audit',
    roleBadge: 'Camera · EXIF Strip',
    summary: 'Capture, crop/enhance/rotate/compress photos <= 5MB with unverified AI vision tag.',
    keyFacts: ['EXIF GPS stripped automatically', '4 image transform tools + Remove', 'Full v1→v2→v3 version trail'],
    related: ['manual_edit', 'chat_v3', 'confirm_dialog', 'ticket_detail'],
  },
  confirm_dialog: {
    title: 'Citizen Confirmation Gate',
    roleBadge: 'DRF → GRV',
    summary: 'No silent ticket creation: citizen verifies Gate 4 summary before creating GRV-0017.',
    keyFacts: ['Draft ID stays linked for audit', 'Centered radius-24 dialog max 320dp', 'Auto-routes to Public Works'],
    related: ['chat_v3', 'complaints', 'ticket_detail', 'manual_edit'],
  },
  complaints: {
    title: 'My Complaints Tracker',
    roleBadge: '4 Seeded Cases',
    summary: 'Filterable list across Potholes, Water Leak, Resolved Streetlight & Safety Case.',
    keyFacts: ['All / Open / Resolved 48dp chips', 'Linked INC-0009 badge on GRV-0017', 'Calm info lock badge for GRV-0008'],
    related: ['ticket_detail', 'resolution', 'notifications', 'chat_v3'],
  },
  ticket_detail: {
    title: 'Ticket Timeline & Photos',
    roleBadge: 'Actor Audit Trail',
    summary: 'Shows linked incident notice, current step accent ring, and 4:3 site photos.',
    keyFacts: ['Icons label 🤖 AI / 👤 Officer / 🙋 You', 'Dark mode photos dimmed to 90%', 'Ask update or add evidence'],
    related: ['complaints', 'resolution', 'notifications', 'evidence'],
  },
  resolution: {
    title: 'Citizen Resolution Check',
    roleBadge: 'Closed-Loop Verify',
    summary: 'Confirms fix completion or reopens with non-destructive secondary button.',
    keyFacts: ['Proposed fix carries AI-assisted chip', 'Reopen is outlined (never red alert)', 'Reopen notifies officer immediately'],
    related: ['ticket_detail', 'complaints', 'notifications', 'settings'],
  },
  notifications: {
    title: 'Privacy-Safe Alerts',
    roleBadge: '2 Unread Updates',
    summary: 'Shows action prompts for GRV-0011 while redacting sensitive GRV-0008 content.',
    keyFacts: ['Accent dot marks unread notifications', 'Tapping jumps straight to ticket', 'Respects 22:00–07:00 quiet hours'],
    related: ['complaints', 'ticket_detail', 'resolution', 'settings'],
  },
  settings: {
    title: 'Theme, Lang & Accessibility',
    roleBadge: 'WCAG AA · +2sp',
    summary: '5% yellow warm palette across System/Light/Dark plus live 100%–200% font scale.',
    keyFacts: ['Never pure #FFF or #000 backgrounds', 'Devanagari +2sp line height avoids clipping', 'Token switches avoid teal default'],
    related: ['whatsapp_modal', 'complaints', 'chat_v2', 'notifications'],
  },
  whatsapp_modal: {
    title: 'WhatsApp Omnichannel Sync',
    roleBadge: 'Twilio / Meta Bridge',
    summary: 'Connect citizen phone via sandbox code to reply & get ticket status on WhatsApp.',
    keyFacts: ['Code: join voice2fix-demo', 'Syncs with same backend & 6 agents', 'Short localized EN/HI/MR replies'],
    related: ['settings', 'notifications', 'chat_v2', 'complaints'],
  },
};

export const WebShowcaseShell: React.FC<WebShowcaseShellProps> = ({
  c,
  mode,
  themePref,
  lang,
  scale,
  scenario,
  devicePreset,
  isCaptureMode,
  draft,
  confirmedTicketId,
  activeTicket,
  onSelectScenario,
  onSelectDevice,
  onChangeTheme,
  onChangeLang,
  onChangeScale,
  children,
}) => {
  const { width, height } = useWindowDimensions();
  const [viewMode, setViewMode] = useState<'focus' | 'trio'>('focus');

  if (Platform.OS !== 'web' || isCaptureMode || width <= 640) {
    return (
      <View
        style={{
          flex: 1,
          minHeight: 0,
          width: '100%',
          height: '100%',
          maxHeight: '100vh' as any,
          backgroundColor: c.bg,
          position: 'relative',
          overflow: 'hidden',
        }}
      >
        {children}
      </View>
    );
  }

  const activeGroup = getScreenGroup(scenario);
  const activeGroupObj = GROUPS.find((g) => g.id === activeGroup) || GROUPS[0];
  const allPages = GROUPS.flatMap((g) => g.pages);
  const meta = PAGE_DETAIL[scenario] || PAGE_DETAIL.chat_v2;
  const dims = DEVICE_DIMS[devicePreset];

  // Calculate exact vertical budget so Left, Center Phone, and Right Columns share identical height without clipping!
  const topStripHeight = 46;
  const flowStripHeight = 30;
  const outerVPad = 16;
  const maxBodyH = Math.max(460, height - topStripHeight - outerVPad * 2 - 8);
  const maxPhoneBoxH = maxBodyH - flowStripHeight - 6;
  const fitScale = Math.min(0.88, Math.max(0.55, maxPhoneBoxH / dims.h));
  const scaledPhoneW = Math.round(dims.w * fitScale);
  const scaledPhoneH = Math.round(dims.h * fitScale);
  const columnHeight = scaledPhoneH + flowStripHeight + 6;

  const labelStyle = getTypeStyle('label', 'en', 1);

  return (
    <View
      style={{
        flex: 1,
        width: '100%',
        height: '100vh' as any,
        maxHeight: '100vh' as any,
        overflow: 'hidden',
        backgroundColor: c.bg,
        paddingHorizontal: 14,
        paddingVertical: 8,
        gap: 8,
      }}
    >
      {/* Top Compact Strip */}
      <View
        style={{
          minHeight: topStripHeight,
          flexDirection: 'row',
          alignItems: 'center',
          justifyContent: 'space-between',
          backgroundColor: c.surface,
          borderRadius: 12,
          borderWidth: 1,
          borderColor: c.border,
          paddingHorizontal: 12,
          paddingVertical: 5,
          gap: 8,
        }}
      >
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
          <View
            style={{
              width: 26,
              height: 26,
              borderRadius: 8,
              backgroundColor: c.primary,
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <AppIcon name="mic" size={14} color={c.onPrimary} />
          </View>
          <Text style={[labelStyle, { color: c.text }]}>Voice2Fix Mobile</Text>
          <View
            style={{
              backgroundColor: c.surface2,
              borderRadius: 6,
              paddingHorizontal: 6,
              paddingVertical: 2,
              borderWidth: 1,
              borderColor: c.borderSubtle,
            }}
          >
            <Text style={{ fontSize: 10, color: c.textSecondary, fontWeight: '600' }}>
              Active: {activeGroupObj.tabNum} · {meta.title}
            </Text>
          </View>
        </View>

        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
          {GROUPS.map((g) => {
            const isCurr = g.id === activeGroup && viewMode === 'focus';
            return (
              <Pressable
                key={g.id}
                onPress={() => {
                  setViewMode('focus');
                  onSelectScenario(g.pages[0].id);
                }}
                style={{
                  flexDirection: 'row',
                  alignItems: 'center',
                  gap: 5,
                  paddingHorizontal: 9,
                  paddingVertical: 4,
                  borderRadius: radius.pill,
                  backgroundColor: isCurr ? c.primaryContainer : c.surface2,
                  borderWidth: isCurr ? 1.5 : 1,
                  borderColor: isCurr ? c.primary : c.border,
                }}
              >
                <AppIcon name={g.icon} size={13} color={isCurr ? c.onPrimaryContainer : c.textSecondary} />
                <Text
                  style={{
                    fontSize: 11,
                    fontWeight: isCurr ? '700' : '500',
                    color: isCurr ? c.onPrimaryContainer : c.text,
                  }}
                >
                  {g.title}
                </Text>
              </Pressable>
            );
          })}

          <Pressable
            onPress={() => setViewMode((v) => (v === 'focus' ? 'trio' : 'focus'))}
            style={{
              flexDirection: 'row',
              alignItems: 'center',
              gap: 4,
              paddingHorizontal: 9,
              paddingVertical: 4,
              borderRadius: radius.pill,
              backgroundColor: viewMode === 'trio' ? c.primary : c.surface2,
              borderWidth: 1,
              borderColor: viewMode === 'trio' ? c.primary : c.borderStrong,
            }}
          >
            <AppIcon name="list" size={13} color={viewMode === 'trio' ? c.onPrimary : c.text} />
            <Text style={{ fontSize: 11, fontWeight: '600', color: viewMode === 'trio' ? c.onPrimary : c.text }}>
              {viewMode === 'trio' ? 'Focus Center' : 'All 3 Screens Grid'}
            </Text>
          </Pressable>
        </View>
      </View>

      {viewMode === 'trio' ? (
        <ScrollView style={{ flex: 1, minHeight: 0 }} contentContainerStyle={{ paddingBottom: 12 }}>
          <View style={{ flexDirection: 'row', gap: 12, justifyContent: 'center', alignItems: 'stretch' }}>
            {GROUPS.map((grp) => (
              <View
                key={grp.id}
                style={{
                  flex: 1,
                  maxWidth: 420,
                  backgroundColor: c.surface,
                  borderRadius: 14,
                  borderWidth: grp.id === activeGroup ? 2 : 1,
                  borderColor: grp.id === activeGroup ? c.primary : c.border,
                  padding: 12,
                  gap: 8,
                }}
              >
                <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                    <AppIcon name={grp.icon} size={15} color={c.primary} />
                    <Text style={{ fontSize: 13, fontWeight: '700', color: c.text }}>{grp.title}</Text>
                  </View>
                  <Text style={{ fontSize: 10, color: c.textTertiary }}>{grp.pages.length} UI pages</Text>
                </View>
                <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
                  {grp.pages.map((pg) => {
                    const isCurr = pg.id === scenario;
                    const pInfo = PAGE_DETAIL[pg.id];
                    return (
                      <Pressable
                        key={pg.id}
                        onPress={() => {
                          setViewMode('focus');
                          onSelectScenario(pg.id);
                        }}
                        style={{
                          width: '48.5%',
                          padding: 8,
                          borderRadius: 10,
                          backgroundColor: isCurr ? c.primaryContainer : c.surface2,
                          borderWidth: isCurr ? 1.5 : 1,
                          borderColor: isCurr ? c.primary : c.borderStrong,
                          gap: 3,
                        }}
                      >
                        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 5 }}>
                          <AppIcon name={pg.icon} size={13} color={isCurr ? c.onPrimaryContainer : c.primary} />
                          <Text
                            numberOfLines={1}
                            style={{
                              fontSize: 12,
                              fontWeight: '700',
                              color: isCurr ? c.onPrimaryContainer : c.text,
                              flex: 1,
                            }}
                          >
                            {pg.label}
                          </Text>
                        </View>
                        <Text
                          numberOfLines={2}
                          style={{ fontSize: 10, color: isCurr ? c.onPrimaryContainer : c.textSecondary }}
                        >
                          {pInfo.summary}
                        </Text>
                      </Pressable>
                    );
                  })}
                </View>
              </View>
            ))}
          </View>
        </ScrollView>
      ) : (
        /* Equal-Height 3-Column Studio: Every column fits identically within viewport height! */
        <View
          style={{
            flex: 1,
            minHeight: 0,
            flexDirection: 'row',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 14,
          }}
        >
          {/* COLUMN 1 (Left): Equal height to Center Phone, ALL 3 Screens + ALL 14 Pages visible without clipping */}
          <View
            style={{
              width: 280,
              height: columnHeight,
              justifyContent: 'space-between',
              gap: 6,
            }}
          >
            {/* Compact Settings Controls */}
            <View
              style={{
                backgroundColor: c.surface,
                borderRadius: 12,
                borderWidth: 1,
                borderColor: c.border,
                padding: 8,
                gap: 5,
              }}
            >
              <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
                <Text style={{ fontSize: 11, fontWeight: '700', color: c.text }}>Controls</Text>
                <Text style={{ fontSize: 10, color: c.textTertiary }}>
                  {devicePreset} · {Math.round(scale * 100)}%
                </Text>
              </View>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 3 }}>
                {(['light', 'dark', 'system'] as ThemePref[]).map((t) => (
                  <MiniChip key={t} label={t} active={themePref === t} onPress={() => onChangeTheme(t)} c={c} />
                ))}
                {(['mr', 'hi', 'en'] as LangCode[]).map((l) => (
                  <MiniChip
                    key={l}
                    label={l === 'mr' ? 'मर' : l === 'hi' ? 'हिं' : 'EN'}
                    active={lang === l}
                    onPress={() => onChangeLang(l)}
                    c={c}
                  />
                ))}
              </View>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 3 }}>
                {(['360x800', '360x640', '390x844', '430x932'] as const).map((d) => (
                  <MiniChip
                    key={d}
                    label={d.replace('x', '×')}
                    active={devicePreset === d}
                    onPress={() => onSelectDevice(d)}
                    c={c}
                  />
                ))}
                {([1, 1.3, 2] as FontScaleOption[]).map((sc) => (
                  <MiniChip
                    key={sc}
                    label={`${Math.round(sc * 100)}%`}
                    active={scale === sc}
                    onPress={() => onChangeScale(sc)}
                    c={c}
                  />
                ))}
              </View>
            </View>

            {/* All 3 Screens Cards grouped evenly inside exact remaining height */}
            {GROUPS.map((grp) => {
              const isActiveGroup = grp.id === activeGroup;
              return (
                <View
                  key={grp.id}
                  style={{
                    backgroundColor: c.surface,
                    borderRadius: 12,
                    borderWidth: isActiveGroup ? 1.5 : 1,
                    borderColor: isActiveGroup ? c.primary : c.border,
                    padding: 8,
                    gap: 4,
                  }}
                >
                  <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
                    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
                      <AppIcon name={grp.icon} size={12} color={isActiveGroup ? c.primary : c.textSecondary} />
                      <Text
                        style={{
                          fontSize: 11,
                          fontWeight: '700',
                          color: isActiveGroup ? c.primary : c.text,
                        }}
                      >
                        {grp.title}
                      </Text>
                    </View>
                    <Text style={{ fontSize: 9, color: c.textTertiary }}>{grp.pages.length}p</Text>
                  </View>

                  <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 4 }}>
                    {grp.pages.map((pg) => {
                      const active = pg.id === scenario;
                      return (
                        <Pressable
                          key={pg.id}
                          onPress={() => onSelectScenario(pg.id)}
                          style={{
                            width: '48.8%',
                            paddingHorizontal: 6,
                            paddingVertical: 4,
                            borderRadius: 7,
                            backgroundColor: active ? c.primaryContainer : c.surface2,
                            borderWidth: active ? 1.5 : 1,
                            borderColor: active ? c.primary : c.borderSubtle,
                            flexDirection: 'row',
                            alignItems: 'center',
                            gap: 4,
                          }}
                        >
                          <AppIcon
                            name={pg.icon}
                            size={11}
                            color={active ? c.onPrimaryContainer : c.textSecondary}
                          />
                          <Text
                            numberOfLines={1}
                            style={{
                              fontSize: 10.5,
                              fontWeight: active ? '700' : '500',
                              color: active ? c.onPrimaryContainer : c.text,
                              flex: 1,
                            }}
                          >
                            {pg.label}
                          </Text>
                        </Pressable>
                      );
                    })}
                  </View>
                </View>
              );
            })}
          </View>

          {/* COLUMN 2 (Center): Live Center Phone + Related Sub-Flow Strip */}
          <View style={{ height: columnHeight, alignItems: 'center', justifyContent: 'space-between' }}>
            <View
              style={{
                height: flowStripHeight,
                flexDirection: 'row',
                alignItems: 'center',
                gap: 4,
                backgroundColor: c.surface,
                borderRadius: radius.pill,
                borderWidth: 1,
                borderColor: c.border,
                paddingHorizontal: 8,
              }}
            >
              {activeGroupObj.pages.slice(0, 5).map((pg, idx) => {
                const active = pg.id === scenario;
                return (
                  <React.Fragment key={pg.id}>
                    <Pressable
                      onPress={() => onSelectScenario(pg.id)}
                      style={{
                        paddingHorizontal: 7,
                        paddingVertical: 2,
                        borderRadius: radius.pill,
                        backgroundColor: active ? c.primary : 'transparent',
                      }}
                    >
                      <Text
                        style={{
                          fontSize: 10.5,
                          fontWeight: active ? '700' : '500',
                          color: active ? c.onPrimary : c.textSecondary,
                        }}
                      >
                        {pg.label}
                      </Text>
                    </Pressable>
                    {idx < Math.min(4, activeGroupObj.pages.length - 1) ? (
                      <Text style={{ fontSize: 10, color: c.textTertiary }}>›</Text>
                    ) : null}
                  </React.Fragment>
                );
              })}
            </View>

            <View
              style={{
                width: scaledPhoneW,
                height: scaledPhoneH,
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <View
                style={{
                  width: dims.w,
                  height: dims.h,
                  backgroundColor: c.bg,
                  borderRadius: 26,
                  borderWidth: 5,
                  borderColor: mode === 'dark' ? c.surface3 : c.borderStrong,
                  overflow: 'hidden',
                  position: 'relative',
                  transform: [{ scale: fitScale }],
                  ...(mode === 'light'
                    ? ({ boxShadow: '0 14px 32px rgba(31,27,19,0.13)' } as any)
                    : {}),
                }}
              >
                {children}
              </View>
            </View>
          </View>

          {/* COLUMN 3 (Right): Equal height to Center Phone, STRICTLY dynamic for the active Center Page */}
          {width >= 1040 ? (
            <View
              style={{
                width: 318,
                height: columnHeight,
                justifyContent: 'space-between',
                gap: 6,
              }}
            >
              {/* Card 1: Current Active Screen Summary */}
              <PanelCard c={c} title={meta.title} badge={meta.roleBadge}>
                <Text style={{ fontSize: 11, color: c.textSecondary, lineHeight: 15 }}>
                  {meta.summary}
                </Text>
                <View style={{ gap: 3 }}>
                  {meta.keyFacts.map((fact) => (
                    <View key={fact} style={{ flexDirection: 'row', alignItems: 'center', gap: 5 }}>
                      <AppIcon name="check" size={12} color={c.success} />
                      <Text style={{ fontSize: 10.5, color: c.text, flex: 1 }}>{fact}</Text>
                    </View>
                  ))}
                </View>
              </PanelCard>

              {/* Card 2: Exact Related UI Pages (4 compact tiles tailored to THIS page!) */}
              <PanelCard c={c} title="Related UI Pages (Tap to Switch)" badge={activeGroupObj.tabNum}>
                <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 5 }}>
                  {meta.related.map((relId) => {
                    const pg = allPages.find((p) => p.id === relId) || allPages[0];
                    const pInfo = PAGE_DETAIL[pg.id];
                    return (
                      <MiniUiTile
                        key={pg.id}
                        icon={pg.icon}
                        title={pg.label}
                        meta={pInfo.roleBadge}
                        active={scenario === pg.id}
                        onPress={() => onSelectScenario(pg.id)}
                        c={c}
                      />
                    );
                  })}
                </View>
              </PanelCard>

              {/* Card 3: Live Context Inspector tailored to Screen Group / Active Ticket */}
              {activeGroup === 'chat' ? (
                <PanelCard
                  c={c}
                  title="Live Draft & Evidence Context"
                  badge={confirmedTicketId ? confirmedTicketId.slice(-9) : `v${draft?.version || 3}`}
                >
                  <View style={{ flexDirection: 'row', gap: 5 }}>
                    <SmallStat label="Session" value="SES-01JD8K..." c={c} />
                    <SmallStat
                      label={`Draft v${draft?.version || 3}`}
                      value={draft?.id.slice(-9) || '1110-0042'}
                      highlight
                      c={c}
                    />
                    <SmallStat
                      label="Ticket"
                      value={confirmedTicketId ? confirmedTicketId.slice(-9) : 'Pending Confirm'}
                      c={c}
                    />
                  </View>
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                    {(draft?.photos || []).slice(0, 2).map((p) => (
                      <Image
                        key={p.id}
                        source={{ uri: p.uri }}
                        style={{
                          width: 40,
                          height: 40,
                          borderRadius: 7,
                          borderWidth: 1,
                          borderColor: c.border,
                          opacity: mode === 'dark' ? 0.9 : 1,
                        }}
                      />
                    ))}
                    <View style={{ flex: 1, gap: 2 }}>
                      <AIHintChip label={`Location: ${draft?.location || 'Gate 4'}`} c={c} lang="en" />
                      <Text style={{ fontSize: 10, color: c.textTertiary }}>
                        EXIF stripped · v1→v{draft?.version || 3} audit
                      </Text>
                    </View>
                  </View>
                </PanelCard>
              ) : null}

              {activeGroup === 'complaints' ? (
                <PanelCard
                  c={c}
                  title={scenario === 'ticket_detail' || scenario === 'resolution' ? `Active: ${(activeTicket || INITIAL_TICKETS[0]).id}` : 'Live Civic Ticket Queue'}
                  badge={`${INITIAL_TICKETS.length} cases`}
                >
                  <View style={{ gap: 4 }}>
                    {INITIAL_TICKETS.map((t) => {
                      const selected =
                        (scenario === 'ticket_detail' || scenario === 'resolution') &&
                        activeTicket?.id === t.id;
                      return (
                        <Pressable
                          key={t.id}
                          onPress={() =>
                            onSelectScenario(t.status === 'resolved' ? 'resolution' : 'ticket_detail')
                          }
                          style={{
                            flexDirection: 'row',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            padding: 5,
                            borderRadius: 7,
                            backgroundColor: selected ? c.primaryContainer : c.surface2,
                            borderWidth: 1,
                            borderColor: selected ? c.primary : c.borderSubtle,
                            gap: 5,
                          }}
                        >
                          <View style={{ flex: 1 }}>
                            <TabularId id={t.id.slice(-9)} c={c} lang="en" />
                            <Text numberOfLines={1} style={{ fontSize: 10, color: c.textSecondary }}>
                              {t.title.en}
                            </Text>
                          </View>
                          <StatusBadge
                            status={t.status}
                            label={t.restricted ? 'Private' : t.status.replace('_', ' ')}
                            c={c}
                            lang="en"
                          />
                        </Pressable>
                      );
                    })}
                  </View>
                </PanelCard>
              ) : null}

              {activeGroup === 'settings' ? (
                <PanelCard c={c} title="5% Yellow Tokens & Sandbox" badge={mode.toUpperCase()}>
                  <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 4 }}>
                    {[
                      { k: 'bg', hex: c.bg },
                      { k: 'surface', hex: c.surface },
                      { k: 'primary', hex: c.primary },
                      { k: 'accent', hex: c.accent },
                    ].map((sw) => (
                      <View
                        key={sw.k}
                        style={{
                          width: '48.5%',
                          flexDirection: 'row',
                          alignItems: 'center',
                          gap: 6,
                          padding: 5,
                          borderRadius: 7,
                          backgroundColor: c.surface2,
                          borderWidth: 1,
                          borderColor: c.borderSubtle,
                        }}
                      >
                        <View
                          style={{
                            width: 18,
                            height: 18,
                            borderRadius: 4,
                            backgroundColor: sw.hex,
                            borderWidth: 1,
                            borderColor: c.border,
                          }}
                        />
                        <View>
                          <Text style={{ fontSize: 10, fontWeight: '700', color: c.text }}>{sw.k}</Text>
                          <Text style={{ fontSize: 9, color: c.textTertiary }}>{sw.hex}</Text>
                        </View>
                      </View>
                    ))}
                  </View>
                  <View style={{ backgroundColor: c.successBg, borderRadius: 7, padding: 6 }}>
                    <Text style={{ fontSize: 10.5, fontWeight: '600', color: c.success }}>
                      WhatsApp Sandbox: join voice2fix-demo (+1 415 523 8886)
                    </Text>
                  </View>
                </PanelCard>
              ) : null}
            </View>
          ) : null}
        </View>
      )}
    </View>
  );
};

/* --- Compact Studio Building Blocks --- */

const PanelCard: React.FC<{
  title: string;
  badge?: string;
  c: ColorTokens;
  children: React.ReactNode;
}> = ({ title, badge, c, children }) => (
  <View
    style={{
      backgroundColor: c.surface,
      borderRadius: 12,
      borderWidth: 1,
      borderColor: c.border,
      padding: 9,
      gap: 6,
    }}
  >
    <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
      <Text numberOfLines={1} style={{ fontSize: 12, fontWeight: '700', color: c.text, flex: 1 }}>
        {title}
      </Text>
      {badge ? (
        <View style={{ backgroundColor: c.surface2, borderRadius: 5, paddingHorizontal: 5, paddingVertical: 1 }}>
          <Text style={{ fontSize: 9.5, fontWeight: '600', color: c.textSecondary }}>{badge}</Text>
        </View>
      ) : null}
    </View>
    {children}
  </View>
);

const MiniUiTile: React.FC<{
  icon: IconName;
  title: string;
  meta: string;
  active: boolean;
  onPress: () => void;
  c: ColorTokens;
}> = ({ icon, title, meta, active, onPress, c }) => (
  <Pressable
    onPress={onPress}
    style={{
      width: '48.8%',
      padding: 6,
      borderRadius: 8,
      backgroundColor: active ? c.primaryContainer : c.surface2,
      borderWidth: active ? 1.5 : 1,
      borderColor: active ? c.primary : c.border,
      gap: 2,
    }}
  >
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
      <AppIcon name={icon} size={12} color={active ? c.onPrimaryContainer : c.primary} />
      <Text
        numberOfLines={1}
        style={{
          fontSize: 10.5,
          fontWeight: '700',
          color: active ? c.onPrimaryContainer : c.text,
          flex: 1,
        }}
      >
        {title}
      </Text>
    </View>
    <Text numberOfLines={1} style={{ fontSize: 9.5, color: active ? c.onPrimaryContainer : c.textTertiary }}>
      {meta}
    </Text>
  </Pressable>
);

const SmallStat: React.FC<{
  label: string;
  value: string;
  highlight?: boolean;
  c: ColorTokens;
}> = ({ label, value, highlight, c }) => (
  <View
    style={{
      flex: 1,
      padding: 5,
      borderRadius: 7,
      backgroundColor: highlight ? c.primaryContainer : c.surface2,
      borderWidth: 1,
      borderColor: highlight ? c.primary : c.borderSubtle,
    }}
  >
    <Text style={{ fontSize: 9.5, color: highlight ? c.onPrimaryContainer : c.textTertiary }}>{label}</Text>
    <Text
      numberOfLines={1}
      style={{ fontSize: 10.5, fontWeight: '700', color: highlight ? c.onPrimaryContainer : c.text }}
    >
      {value}
    </Text>
  </View>
);

const MiniChip: React.FC<{
  label: string;
  active: boolean;
  onPress: () => void;
  c: ColorTokens;
}> = ({ label, active, onPress, c }) => (
  <Pressable
    onPress={onPress}
    style={{
      paddingHorizontal: 6,
      paddingVertical: 2,
      borderRadius: radius.pill,
      backgroundColor: active ? c.primaryContainer : c.surface2,
      borderWidth: active ? 1.5 : 1,
      borderColor: active ? c.primary : c.borderStrong,
    }}
  >
    <Text
      style={{
        fontSize: 10,
        fontWeight: active ? '700' : '500',
        color: active ? c.onPrimaryContainer : c.text,
      }}
    >
      {label}
    </Text>
  </Pressable>
);
