import React, { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { AppIcon } from '../components/AppIcon';
import { BotTypingBubble, ChatBubble } from '../components/ChatBubble';
import { Composer } from '../components/Composer';
import { Snackbar, VButton } from '../components/DesignSystem';
import { DraftCard } from '../components/DraftCard';
import type { ChatMessage, DraftData } from '../data/demoData';
import type { AppStrings } from '../i18n/strings';
import type { ColorTokens, FontScaleOption, LangCode, ThemeMode } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';

export interface ChatScreenProps {
  messages: ChatMessage[];
  draft: DraftData | null;
  draftCancelled: boolean;
  confirmedTicketId: string | null;
  isTyping: boolean;
  isRecording: boolean;
  composerText: string;
  modifyChatMode: boolean;
  snackbarMessage: string | null;
  c: ColorTokens;
  mode: ThemeMode;
  lang: LangCode;
  scale: FontScaleOption;
  s: AppStrings;
  onChangeComposerText: (t: string) => void;
  onSendText: () => void;
  onStartRecording: () => void;
  onStopRecording: () => void;
  onCancelRecording: () => void;
  onOpenEvidence: () => void;
  onConfirmPress: () => void;
  onModifyPress: () => void;
  onCancelDraft: () => void;
  onRestartDraft: () => void;
  onRemovePhoto: (id: string) => void;
  onFillMissing: (chipLabel: string) => void;
  onFixTranscript: (msg: ChatMessage) => void;
  onSimulateModifyVoice: () => void;
  onTrackTicket: () => void;
}

export const ChatScreen: React.FC<ChatScreenProps> = ({
  messages,
  draft,
  draftCancelled,
  confirmedTicketId,
  isTyping,
  isRecording,
  composerText,
  modifyChatMode,
  snackbarMessage,
  c,
  mode,
  lang,
  scale,
  s,
  onChangeComposerText,
  onSendText,
  onStartRecording,
  onStopRecording,
  onCancelRecording,
  onOpenEvidence,
  onConfirmPress,
  onModifyPress,
  onCancelDraft,
  onRestartDraft,
  onRemovePhoto,
  onFillMissing,
  onFixTranscript,
  onSimulateModifyVoice,
  onTrackTicket,
}) => {
  const [readHighlight] = useState(false);

  return (
    <View style={{ flex: 1, minHeight: 0, backgroundColor: c.bg }}>
      <ScrollView
        style={{ flex: 1, minHeight: 0 }}
        contentContainerStyle={{
          paddingHorizontal: space.lg,
          paddingTop: space.md,
          paddingBottom: space.md,
        }}
        showsVerticalScrollIndicator={false}
      >
        {messages.map((msg, idx) => {
          if (msg.kind === 'draft') {
            if (!draft || draftCancelled) return null;
            return (
              <DraftCard
                key={msg.id}
                draft={draft}
                c={c}
                mode={mode}
                lang={lang}
                scale={scale}
                s={s}
                confirmedTicketId={confirmedTicketId}
                highlightChanged={readHighlight}
                onConfirmPress={onConfirmPress}
                onModifyPress={onModifyPress}
                onCancelPress={onCancelDraft}
                onRemovePhoto={onRemovePhoto}
                onOpenEvidence={onOpenEvidence}
                onFillMissing={onFillMissing}
                onTrackTicket={onTrackTicket}
              />
            );
          }

          const prev = idx > 0 ? messages[idx - 1] : null;
          const showAvatar = msg.sender === 'bot' && (!prev || prev.sender !== 'bot');

          return (
            <ChatBubble
              key={msg.id}
              message={msg}
              lang={lang}
              scale={scale}
              c={c}
              showAvatar={showAvatar}
              fixTranscriptLabel={s.chat.fixTranscript}
              onFixTranscript={onFixTranscript}
            />
          );
        })}

        {/* If draft was appended after Modify chat turns, ensure latest DraftCard renders at bottom when needed */}
        {draft && !draftCancelled && !messages.some((m) => m.kind === 'draft') ? (
          <DraftCard
            draft={draft}
            c={c}
            mode={mode}
            lang={lang}
            scale={scale}
            s={s}
            confirmedTicketId={confirmedTicketId}
            highlightChanged={readHighlight}
            onConfirmPress={onConfirmPress}
            onModifyPress={onModifyPress}
            onCancelPress={onCancelDraft}
            onRemovePhoto={onRemovePhoto}
            onOpenEvidence={onOpenEvidence}
            onFillMissing={onFillMissing}
            onTrackTicket={onTrackTicket}
          />
        ) : null}

        {isTyping ? <BotTypingBubble c={c} /> : null}

        {draftCancelled ? (
          <View
            style={{
              backgroundColor: c.surface,
              borderRadius: radius.card,
              borderWidth: 1,
              borderColor: c.border,
              padding: space.xl,
              alignItems: 'center',
              gap: space.md,
              marginTop: space.sm,
            }}
          >
            <AppIcon name="inbox" size={40} color={c.textTertiary} />
            <Text style={[getTypeStyle('body', lang, scale), { color: c.textSecondary, textAlign: 'center' }]}>
              {s.complaints.emptySub}
            </Text>
            <VButton
              label={s.complaints.emptyAction}
              variant="primary"
              icon="mic"
              onPress={onRestartDraft}
              c={c}
              lang={lang}
              scale={scale}
            />
          </View>
        ) : null}
      </ScrollView>

      {snackbarMessage ? (
        <Snackbar
          message={snackbarMessage}
          actionLabel={confirmedTicketId ? s.chat.trackTicket : undefined}
          onAction={confirmedTicketId ? onTrackTicket : undefined}
          c={c}
          lang={lang}
          scale={scale}
        />
      ) : null}

      <Composer
        value={composerText}
        onChangeText={onChangeComposerText}
        onSendText={onSendText}
        onAttachPress={onOpenEvidence}
        isRecording={isRecording}
        onStartRecording={onStartRecording}
        onStopRecording={onStopRecording}
        onCancelRecording={onCancelRecording}
        hasActivePrimaryDraftButton={Boolean(draft && !draftCancelled)}
        quickVoiceSuggestion={modifyChatMode && !confirmedTicketId ? s.chat.quickSendVoice : undefined}
        onUseQuickVoice={modifyChatMode && !confirmedTicketId ? onSimulateModifyVoice : undefined}
        placeholder={s.chat.composerPlaceholder}
        recordingLabel={s.chat.recordingLabel}
        c={c}
        lang={lang}
        scale={scale}
      />
    </View>
  );
};
