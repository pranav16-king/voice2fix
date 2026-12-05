import React, { useState } from 'react';
import { Image, Platform, Pressable, Text, View } from 'react-native';
import { AppIcon } from './AppIcon';
import { AIHintChip, StatusBadge, TabularId, UrgencyBadge, VButton } from './DesignSystem';
import type { DraftData } from '../data/demoData';
import type { AppStrings } from '../i18n/strings';
import type { ColorTokens, FontScaleOption, LangCode, ThemeMode } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';

export interface DraftCardProps {
  draft: DraftData;
  c: ColorTokens;
  mode: ThemeMode;
  lang: LangCode;
  scale: FontScaleOption;
  s: AppStrings;
  confirmedTicketId: string | null;
  highlightChanged?: boolean;
  onConfirmPress: () => void;
  onModifyPress: () => void;
  onCancelPress: () => void;
  onRemovePhoto: (photoId: string) => void;
  onOpenEvidence: () => void;
  onFillMissing: (chipLabel: string) => void;
  onTrackTicket: () => void;
}

export const DraftCard: React.FC<DraftCardProps> = ({
  draft,
  c,
  mode,
  lang,
  scale,
  s,
  confirmedTicketId,
  highlightChanged = false,
  onConfirmPress,
  onModifyPress,
  onCancelPress,
  onRemovePhoto,
  onOpenEvidence,
  onFillMissing,
  onTrackTicket,
}) => {
  const [expanded, setExpanded] = useState(false);

  const isConfirmed = Boolean(confirmedTicketId);
  const titleM = getTypeStyle('titleM', lang, scale);
  const bodyStyle = getTypeStyle('body', lang, scale);
  const bodyS = getTypeStyle('bodyS', lang, scale);
  const labelStyle = getTypeStyle('label', lang, scale);
  const captionStyle = getTypeStyle('caption', lang, scale);

  const urgencyLabel =
    draft.urgency === 'high'
      ? s.manualEdit.urgencyHigh
      : draft.urgency === 'medium'
        ? s.manualEdit.urgencyMedium
        : s.manualEdit.urgencyLow;

  const locChanged = draft.changedFields.includes('location') || highlightChanged;
  const descriptionText = lang === 'en' ? draft.descriptionEn : draft.descriptionOriginal;

  return (
    <View
      nativeID="draft-card"
      accessible
      accessibilityLabel={`${isConfirmed ? s.chat.ticketCardTitle : s.chat.draftCardTitle} ${confirmedTicketId || draft.id}`}
      style={{
        width: '100%',
        backgroundColor: c.surface,
        borderRadius: radius.card,
        borderWidth: 1,
        borderColor: c.border,
        overflow: 'hidden',
        flexDirection: 'row',
        marginBottom: space.xs,
      }}
    >
      {/* 4 dp accent stripe strictly reserved for Draft card (turns success after confirm) */}
      <View
        style={{
          width: 4,
          backgroundColor: isConfirmed ? c.success : c.accent,
        }}
      />

      <View style={{ flex: 1, paddingHorizontal: 11, paddingVertical: 9, gap: 5 }}>
        {/* Header row */}
        <View style={{ gap: 4 }}>
          <View
            style={{
              flexDirection: 'row',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: 8,
            }}
          >
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap', flex: 1 }}>
              <AppIcon name={isConfirmed ? 'check' : 'list'} size={18} color={isConfirmed ? c.success : c.text} />
              <Text style={[titleM, { color: c.text }]}>
                {isConfirmed ? s.chat.ticketCardTitle : s.chat.draftCardTitle}
              </Text>
              <TabularId id={confirmedTicketId || draft.id} c={c} lang={lang} scale={scale} />
            </View>

            {isConfirmed ? (
              <StatusBadge status="received" label={s.statuses.received} c={c} lang={lang} scale={scale} />
            ) : (
              <View
                style={{
                  backgroundColor: c.surface2,
                  borderColor: c.border,
                  borderWidth: 1,
                  borderRadius: radius.pill,
                  paddingHorizontal: 10,
                  paddingVertical: 2,
                }}
              >
                <Text style={[captionStyle, { color: c.textSecondary, fontWeight: '600' }]}>
                  v{draft.version}
                </Text>
              </View>
            )}
          </View>

          <View style={{ flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
            <AIHintChip label={s.chat.aiLabel} c={c} lang={lang} scale={scale} />
            {draft.changedFields.length > 0 && !isConfirmed ? (
              <View
                style={{
                  flexDirection: 'row',
                  alignItems: 'center',
                  gap: 5,
                  backgroundColor: c.warningBg,
                  borderRadius: radius.badge,
                  paddingHorizontal: 8,
                  paddingVertical: 4,
                }}
              >
                <AppIcon name="check" size={14} color={c.warning} />
                <Text style={[captionStyle, { color: c.warning, fontWeight: '600' }]}>
                  {s.chat.changedBadge}: {s.chat.location}
                </Text>
              </View>
            ) : null}
          </View>
        </View>

        <View style={{ height: 1, backgroundColor: c.borderSubtle }} />

        {/* Structured fields */}
        <View style={{ gap: 5 }}>
          <View style={{ flexDirection: 'row', gap: space.md, alignItems: 'flex-start' }}>
            <View style={{ flex: 1, gap: 1 }}>
              <Text style={[captionStyle, { color: c.textTertiary }]}>{s.chat.category}</Text>
              <Text style={[bodyS, { color: c.text, fontWeight: '600' }]}>{draft.category}</Text>
            </View>
            <View style={{ gap: 1, alignItems: 'flex-end' }}>
              <Text style={[captionStyle, { color: c.textTertiary }]}>{s.chat.language}</Text>
              <Text style={[bodyS, { color: c.text, fontWeight: '600' }]}>{draft.detectedLang}</Text>
            </View>
          </View>

          <View style={{ flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'space-between', flexWrap: 'wrap', gap: 6 }}>
            <View style={{ flex: 1, minWidth: 140, gap: 1 }}>
              <Text style={[captionStyle, { color: c.textTertiary }]}>{s.chat.location}</Text>
              <View
                style={{
                  alignSelf: 'flex-start',
                  backgroundColor: locChanged ? c.primaryContainer : 'transparent',
                  borderRadius: locChanged ? 8 : 0,
                  paddingHorizontal: locChanged ? 8 : 0,
                  paddingVertical: locChanged ? 2 : 0,
                }}
              >
                <Text
                  style={[
                    bodyS,
                    {
                      color: locChanged ? c.onPrimaryContainer : c.text,
                      fontWeight: locChanged ? '600' : '500',
                    },
                  ]}
                >
                  {draft.location}
                </Text>
              </View>
            </View>

            <View style={{ gap: 2 }}>
              <UrgencyBadge urgency={draft.urgency} label={urgencyLabel} c={c} lang={lang} scale={scale} />
            </View>
          </View>

          <View style={{ gap: 1 }}>
            <Text style={[captionStyle, { color: c.textTertiary }]}>{s.chat.description}</Text>
            <Text
              numberOfLines={expanded ? undefined : 2}
              style={[bodyStyle, { color: c.text }]}
            >
              {descriptionText}
            </Text>
            <Pressable
              onPress={() => setExpanded((e) => !e)}
              accessibilityRole="button"
              style={{ alignSelf: 'flex-start', paddingVertical: 0 }}
            >
              <Text style={[labelStyle, { color: c.primary }]}>
                {expanded ? s.chat.readLess : s.chat.readMore}
              </Text>
            </Pressable>
          </View>

          {/* Missing chips */}
          {!isConfirmed && draft.missingDetails.length > 0 ? (
            <View style={{ gap: 2 }}>
              <Text style={[captionStyle, { color: c.textTertiary }]}>{s.chat.missingDetails}</Text>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
                {draft.missingDetails.map((chip) => (
                  <Pressable
                    key={chip}
                    onPress={() => onFillMissing(chip)}
                    accessibilityRole="button"
                    accessibilityLabel={`Add ${chip}`}
                    style={({ pressed }) => [
                      {
                        minHeight: 32,
                        flexDirection: 'row',
                        alignItems: 'center',
                        gap: 6,
                        paddingHorizontal: 12,
                        paddingVertical: 3,
                        borderRadius: radius.pill,
                        borderWidth: 1.5,
                        borderColor: c.borderStrong,
                        backgroundColor: c.surface2,
                        opacity: pressed ? 0.8 : 1,
                      },
                      Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
                    ]}
                  >
                    <AppIcon name="plus" size={14} color={c.primary} />
                    <Text style={[labelStyle, { color: c.text }]}>{chip}</Text>
                  </Pressable>
                ))}
              </View>
            </View>
          ) : null}

          {/* Photos strip: 72x72 thumbs + 32dp remove inside 48dp hit + Add Photo */}
          <View style={{ gap: 4 }}>
            <Text style={[captionStyle, { color: c.textTertiary }]}>
              {s.chat.photos} ({draft.photos.length}/5)
            </Text>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm, alignItems: 'center' }}>
              {draft.photos.map((photo, idx) => (
                <View key={photo.id} style={{ position: 'relative', width: 72, height: 72 }}>
                  <Pressable
                    onPress={onOpenEvidence}
                    accessibilityRole="button"
                    accessibilityLabel={`Inspect photo ${idx + 1}: ${photo.name}`}
                    style={{ width: 72, height: 72, borderRadius: 12, overflow: 'hidden' }}
                  >
                    <Image
                      source={{ uri: photo.uri }}
                      accessibilityLabel={lang === 'mr' ? photo.captionMr : lang === 'hi' ? photo.captionHi : photo.captionEn}
                      style={{
                        width: 72,
                        height: 72,
                        borderRadius: 12,
                        opacity: mode === 'dark' ? 0.9 : 1,
                        borderWidth: 1,
                        borderColor: c.border,
                      }}
                    />
                  </Pressable>
                  {!isConfirmed ? (
                    <Pressable
                      onPress={() => onRemovePhoto(photo.id)}
                      accessibilityRole="button"
                      accessibilityLabel={`Remove photo ${idx + 1}`}
                      style={{
                        position: 'absolute',
                        top: -8,
                        right: -8,
                        width: 48,
                        height: 48,
                        alignItems: 'center',
                        justifyContent: 'center',
                      }}
                    >
                      <View
                        style={{
                          width: 28,
                          height: 28,
                          borderRadius: 14,
                          backgroundColor: c.surface,
                          borderWidth: 1.5,
                          borderColor: c.borderStrong,
                          alignItems: 'center',
                          justifyContent: 'center',
                        }}
                      >
                        <AppIcon name="close" size={14} color={c.text} />
                      </View>
                    </Pressable>
                  ) : null}
                </View>
              ))}

              {!isConfirmed ? (
                <Pressable
                  onPress={onOpenEvidence}
                  accessibilityRole="button"
                  accessibilityLabel={s.chat.addPhoto}
                  style={({ pressed }) => [
                    {
                      width: 72,
                      height: 72,
                      borderRadius: 12,
                      borderWidth: 1.5,
                      borderStyle: 'dashed',
                      borderColor: c.borderStrong,
                      backgroundColor: c.surface2,
                      alignItems: 'center',
                      justifyContent: 'center',
                      padding: 4,
                      gap: 2,
                      opacity: pressed ? 0.8 : 1,
                    },
                    Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
                  ]}
                >
                  <AppIcon name="plus" size={20} color={c.primary} />
                  <Text
                    style={[
                      captionStyle,
                      { color: c.primary, fontWeight: '600', textAlign: 'center', lineHeight: 14 },
                    ]}
                  >
                    {s.chat.addPhoto}
                  </Text>
                </Pressable>
              ) : null}
            </View>
          </View>
        </View>

        <View style={{ height: 1, backgroundColor: c.borderSubtle }} />

        {/* Footer actions: strict One Filled Primary button rule */}
        {isConfirmed ? (
          <VButton
            label={s.chat.trackTicket}
            variant="primary"
            icon="list"
            fullWidth
            onPress={onTrackTicket}
            c={c}
            lang={lang}
            scale={scale}
          />
        ) : (
          <View style={{ gap: 6 }}>
            <Text style={[captionStyle, { color: c.textTertiary }]}>
              {s.chat.aiConfidencePrefix}: {draft.aiConfidence.toFixed(2)} · {s.chat.aiLabel}
            </Text>

            <VButton
              label={s.chat.confirm}
              variant="primary"
              icon="check"
              fullWidth
              onPress={onConfirmPress}
              c={c}
              lang={lang}
              scale={scale}
            />

            <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.sm }}>
              <VButton
                label={s.chat.modify}
                variant="secondary"
                icon="edit"
                onPress={onModifyPress}
                c={c}
                lang={lang}
                scale={scale}
                style={{ flex: 1 }}
              />
              <VButton
                label={s.chat.cancel}
                variant="tertiary"
                icon="close"
                onPress={onCancelPress}
                c={c}
                lang={lang}
                scale={scale}
                style={{ flex: 1 }}
              />
            </View>
          </View>
        )}
      </View>
    </View>
  );
};
