import React, { useState } from 'react';
import { Image, ScrollView, Text, View } from 'react-native';
import { AppBar } from '../components/AppBar';
import { AppIcon } from '../components/AppIcon';
import {
  AIHintChip,
  RestrictedNotice,
  Snackbar,
  StatusBadge,
  TabularId,
  VButton,
} from '../components/DesignSystem';
import { TimelineList } from '../components/TimelineList';
import type { ComplaintTicket } from '../data/demoData';
import type { AppStrings } from '../i18n/strings';
import type { ColorTokens, FontScaleOption, LangCode, ThemeMode } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';

export interface TicketDetailScreenProps {
  ticket: ComplaintTicket;
  c: ColorTokens;
  mode: ThemeMode;
  lang: LangCode;
  scale: FontScaleOption;
  s: AppStrings;
  onBack: () => void;
  onOpenLang: () => void;
  onReviewResolution: () => void;
  onOpenEvidence: () => void;
}

export const TicketDetailScreen: React.FC<TicketDetailScreenProps> = ({
  ticket,
  c,
  mode,
  lang,
  scale,
  s,
  onBack,
  onOpenLang,
  onReviewResolution,
  onOpenEvidence,
}) => {
  const [updatePinged, setUpdatePinged] = useState(false);

  const titleM = getTypeStyle('titleM', lang, scale);
  const bodyStyle = getTypeStyle('body', lang, scale);
  const bodyS = getTypeStyle('bodyS', lang, scale);
  const labelStyle = getTypeStyle('label', lang, scale);
  const captionStyle = getTypeStyle('caption', lang, scale);

  const shortId = ticket.id.replace('20261110-', '').replace('20261109-', '').replace('20261108-', '').replace('20261107-', '');

  return (
    <View style={{ flex: 1, minHeight: 0, backgroundColor: c.bg }}>
      <AppBar
        title={shortId}
        lang={lang}
        langChipLabel={s.langChip}
        scale={scale}
        c={c}
        onBack={onBack}
        onOpenLang={onOpenLang}
        backLabel={s.detail.back}
      />

      <ScrollView
        style={{ flex: 1, minHeight: 0 }}
        contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: space.xxl }}
        showsVerticalScrollIndicator={false}
      >
        {/* Summary card */}
        <View
          style={{
            backgroundColor: c.surface,
            borderRadius: radius.card,
            borderWidth: 1,
            borderColor: c.border,
            padding: space.lg,
            gap: space.sm,
          }}
        >
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
            <TabularId id={ticket.id} c={c} lang={lang} scale={scale} />
            <StatusBadge
              status={ticket.status}
              label={s.statuses[ticket.status]}
              c={c}
              lang={lang}
              scale={scale}
            />
          </View>

          <Text style={[titleM, { color: c.text }]}>{ticket.title[lang]}</Text>
          <Text style={[bodyS, { color: c.textSecondary }]}>
            {ticket.category} · {ticket.location}
          </Text>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 2 }}>
            <Text style={[captionStyle, { color: c.textTertiary }]}>{s.detail.department}:</Text>
            <Text style={[labelStyle, { color: c.text }]}>{ticket.department}</Text>
          </View>
        </View>

        {ticket.restricted ? (
          <RestrictedNotice text={s.complaints.restrictedNote} c={c} lang={lang} scale={scale} />
        ) : null}

        {ticket.linkedIncidentId ? (
          <View
            style={{
              flexDirection: 'row',
              alignItems: 'flex-start',
              gap: 10,
              backgroundColor: c.infoBg,
              borderRadius: radius.input,
              padding: space.md,
              borderWidth: 1,
              borderColor: c.borderSubtle,
            }}
          >
            <View style={{ marginTop: 2 }}>
              <AppIcon name="info" size={18} color={c.info} />
            </View>
            <Text style={[bodyS, { color: c.info, fontWeight: '500', flex: 1 }]}>
              {s.detail.linkedInfo}
            </Text>
          </View>
        ) : null}

        {/* Status Timeline */}
        <View
          style={{
            backgroundColor: c.surface,
            borderRadius: radius.card,
            borderWidth: 1,
            borderColor: c.border,
            padding: space.lg,
            gap: space.md,
          }}
        >
          <Text style={[titleM, { color: c.text }]}>{s.detail.timelineTitle}</Text>
          <TimelineList steps={ticket.timeline} c={c} lang={lang} scale={scale} s={s} />
        </View>

        {/* Full-width 4:3 photos (dimmed 0.9 opacity in dark theme per §3.6) */}
        {ticket.photos.length > 0 ? (
          <View
            style={{
              backgroundColor: c.surface,
              borderRadius: radius.card,
              borderWidth: 1,
              borderColor: c.border,
              padding: space.lg,
              gap: space.md,
            }}
          >
            <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
              <Text style={[titleM, { color: c.text }]}>{s.detail.photosTitle}</Text>
              <AIHintChip label={s.chat.aiLabel} c={c} lang={lang} scale={scale} />
            </View>

            {ticket.photos.map((photo) => (
              <View key={photo.id} style={{ gap: 6 }}>
                <Image
                  source={{ uri: photo.uri }}
                  accessibilityLabel={lang === 'mr' ? photo.captionMr : lang === 'hi' ? photo.captionHi : photo.captionEn}
                  style={{
                    width: '100%',
                    aspectRatio: 4 / 3,
                    borderRadius: 12,
                    opacity: mode === 'dark' ? 0.9 : 1,
                    borderWidth: 1,
                    borderColor: c.border,
                  }}
                />
                <Text style={[bodyStyle, { color: c.text }]}>
                  {lang === 'mr' ? photo.captionMr : lang === 'hi' ? photo.captionHi : photo.captionEn}
                </Text>
                <Text style={[captionStyle, { color: c.textTertiary }]}>
                  {photo.detected} · {photo.sizeLabel}
                </Text>
              </View>
            ))}
          </View>
        ) : null}
      </ScrollView>

      {updatePinged ? (
        <Snackbar
          message="Reminder sent to assigned department officer."
          c={c}
          lang={lang}
          scale={scale}
        />
      ) : null}

      {/* Footer actions: strict max 1 filled primary CTA */}
      <View
        style={{
          backgroundColor: c.surface,
          borderTopWidth: 1,
          borderTopColor: c.borderSubtle,
          padding: space.lg,
        }}
      >
        {ticket.status === 'resolved' && ticket.proposedFix ? (
          <VButton
            label={s.detail.reviewFix}
            variant="primary"
            icon="check"
            fullWidth
            onPress={onReviewResolution}
            c={c}
            lang={lang}
            scale={scale}
          />
        ) : (
          <View style={{ flexDirection: 'row', gap: space.sm }}>
            <VButton
              label={s.detail.addPhoto}
              variant="secondary"
              icon="camera"
              onPress={onOpenEvidence}
              c={c}
              lang={lang}
              scale={scale}
              style={{ flex: 1 }}
            />
            <VButton
              label={s.detail.askUpdate}
              variant="tertiary"
              icon="bell"
              onPress={() => setUpdatePinged(true)}
              c={c}
              lang={lang}
              scale={scale}
              style={{ flex: 1 }}
            />
          </View>
        )}
      </View>
    </View>
  );
};
