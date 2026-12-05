import React, { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { AppBar } from '../components/AppBar';
import { AppIcon } from '../components/AppIcon';
import { AIHintChip, Snackbar, StatusBadge, TabularId, VButton } from '../components/DesignSystem';
import type { ComplaintTicket } from '../data/demoData';
import type { AppStrings } from '../i18n/strings';
import type { ColorTokens, FontScaleOption, LangCode } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';

export interface ResolutionScreenProps {
  ticket: ComplaintTicket;
  c: ColorTokens;
  lang: LangCode;
  scale: FontScaleOption;
  s: AppStrings;
  onBack: () => void;
  onOpenLang: () => void;
  onConfirmFixed: (ticketId: string) => void;
  onReopenTicket: (ticketId: string) => void;
}

export const ResolutionScreen: React.FC<ResolutionScreenProps> = ({
  ticket,
  c,
  lang,
  scale,
  s,
  onBack,
  onOpenLang,
  onConfirmFixed,
  onReopenTicket,
}) => {
  const [outcome, setOutcome] = useState<'none' | 'fixed' | 'reopened'>('none');

  const titleL = getTypeStyle('titleL', lang, scale);
  const titleM = getTypeStyle('titleM', lang, scale);
  const bodyStyle = getTypeStyle('body', lang, scale);
  const bodyS = getTypeStyle('bodyS', lang, scale);

  return (
    <View style={{ flex: 1, minHeight: 0, backgroundColor: c.bg }}>
      <AppBar
        title={s.resolution.title}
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
        <View style={{ gap: space.sm }}>
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
            <TabularId id={ticket.id} c={c} lang={lang} scale={scale} />
            <StatusBadge
              status={outcome === 'reopened' ? 'reopened' : ticket.status}
              label={s.statuses[outcome === 'reopened' ? 'reopened' : ticket.status]}
              c={c}
              lang={lang}
              scale={scale}
            />
          </View>
          <Text style={[titleL, { color: c.text }]}>{s.resolution.question}</Text>
          <Text style={[bodyStyle, { color: c.textSecondary }]}>{ticket.title[lang]}</Text>
        </View>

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
            <Text style={[titleM, { color: c.text }]}>{s.resolution.proposedFix}</Text>
            <AIHintChip label={s.resolution.aiLabel} c={c} lang={lang} scale={scale} />
          </View>

          <Text style={[bodyStyle, { color: c.text }]}>
            {ticket.proposedFix ? ticket.proposedFix[lang] : ticket.estimate[lang]}
          </Text>

          <View
            style={{
              flexDirection: 'row',
              alignItems: 'center',
              gap: 8,
              backgroundColor: c.infoBg,
              borderRadius: radius.input,
              padding: space.md,
            }}
          >
            <AppIcon name="info" size={18} color={c.info} />
            <Text style={[bodyS, { color: c.info, flex: 1 }]}>{s.resolution.disputeNote}</Text>
          </View>
        </View>

        {outcome !== 'none' ? (
          <Snackbar
            message={outcome === 'fixed' ? s.resolution.closedSnackbar : s.resolution.reopenedSnackbar}
            c={c}
            lang={lang}
            scale={scale}
          />
        ) : null}

        {/* Exactly ONE primary CTA + ONE outlined secondary button (never destructive red per §7.1!) */}
        <View style={{ gap: space.md }}>
          <VButton
            label={s.resolution.confirmFixed}
            variant="primary"
            icon="check"
            fullWidth
            onPress={() => {
              setOutcome('fixed');
              onConfirmFixed(ticket.id);
            }}
            c={c}
            lang={lang}
            scale={scale}
          />

          <VButton
            label={s.resolution.disputeReopen}
            variant="secondary"
            icon="reopen"
            fullWidth
            onPress={() => {
              setOutcome('reopened');
              onReopenTicket(ticket.id);
            }}
            c={c}
            lang={lang}
            scale={scale}
          />
        </View>
      </ScrollView>
    </View>
  );
};
