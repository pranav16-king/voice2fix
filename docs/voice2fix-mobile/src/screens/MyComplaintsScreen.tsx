import React, { useState } from 'react';
import { Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { AppIcon } from '../components/AppIcon';
import {
  FilterChip,
  RestrictedNotice,
  StatusBadge,
  TabularId,
  VButton,
} from '../components/DesignSystem';
import type { ComplaintTicket } from '../data/demoData';
import type { AppStrings } from '../i18n/strings';
import type { ColorTokens, FontScaleOption, LangCode } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';

export interface MyComplaintsScreenProps {
  tickets: ComplaintTicket[];
  c: ColorTokens;
  lang: LangCode;
  scale: FontScaleOption;
  s: AppStrings;
  onSelectTicket: (ticket: ComplaintTicket) => void;
  onReviewResolution: (ticket: ComplaintTicket) => void;
  onStartComplaint: () => void;
}

export const MyComplaintsScreen: React.FC<MyComplaintsScreenProps> = ({
  tickets,
  c,
  lang,
  scale,
  s,
  onSelectTicket,
  onReviewResolution,
  onStartComplaint,
}) => {
  const [filter, setFilter] = useState<'all' | 'open' | 'resolved'>('all');

  const bodyStyle = getTypeStyle('body', lang, scale);
  const bodyS = getTypeStyle('bodyS', lang, scale);
  const captionStyle = getTypeStyle('caption', lang, scale);
  const labelStyle = getTypeStyle('label', lang, scale);

  const filtered = tickets.filter((t) => {
    if (filter === 'all') return true;
    if (filter === 'resolved') return t.status === 'resolved';
    return t.status !== 'resolved';
  });

  return (
    <View style={{ flex: 1, minHeight: 0, backgroundColor: c.bg }}>
      <ScrollView
        style={{ flex: 1, minHeight: 0 }}
        contentContainerStyle={{ padding: space.lg, gap: space.md, paddingBottom: space.xxl }}
        showsVerticalScrollIndicator={false}
      >
        {/* 3 Filter Chips (48dp touch area per §6.3) */}
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
          <FilterChip
            label={s.complaints.filterAll}
            selected={filter === 'all'}
            onPress={() => setFilter('all')}
            c={c}
            lang={lang}
            scale={scale}
          />
          <FilterChip
            label={s.complaints.filterOpen}
            selected={filter === 'open'}
            onPress={() => setFilter('open')}
            c={c}
            lang={lang}
            scale={scale}
          />
          <FilterChip
            label={s.complaints.filterResolved}
            selected={filter === 'resolved'}
            onPress={() => setFilter('resolved')}
            c={c}
            lang={lang}
            scale={scale}
          />
        </View>

        {filtered.length === 0 ? (
          <View
            style={{
              backgroundColor: c.surface,
              borderRadius: radius.card,
              borderWidth: 1,
              borderColor: c.border,
              padding: space.xl,
              alignItems: 'center',
              gap: space.md,
              marginTop: space.md,
            }}
          >
            <AppIcon name="inbox" size={48} color={c.textTertiary} />
            <Text style={[bodyStyle, { color: c.textSecondary, textAlign: 'center' }]}>
              {s.complaints.emptyTitle}
            </Text>
            <VButton
              label={s.complaints.emptyAction}
              variant="primary"
              icon="mic"
              onPress={onStartComplaint}
              c={c}
              lang={lang}
              scale={scale}
            />
          </View>
        ) : (
          filtered.map((ticket) => (
            <Pressable
              key={ticket.id}
              onPress={() => onSelectTicket(ticket)}
              accessibilityRole="button"
              accessibilityLabel={`${ticket.id}, ${ticket.title[lang]}, ${s.statuses[ticket.status]}`}
              style={({ pressed }) => [
                {
                  minHeight: 72,
                  backgroundColor: c.surface,
                  borderRadius: radius.card,
                  borderWidth: 1,
                  borderColor: c.border,
                  padding: space.lg,
                  gap: space.sm,
                  opacity: pressed ? 0.88 : 1,
                },
                Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
              ]}
            >
              <View
                style={{
                  flexDirection: 'row',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  flexWrap: 'wrap',
                  gap: 8,
                }}
              >
                <TabularId id={ticket.id} c={c} lang={lang} scale={scale} />
                <StatusBadge
                  status={ticket.status}
                  label={s.statuses[ticket.status]}
                  c={c}
                  lang={lang}
                  scale={scale}
                />
              </View>

              <Text style={[bodyStyle, { color: c.text, fontWeight: '600' }]}>
                {ticket.title[lang]}
              </Text>

              <Text style={[bodyS, { color: c.textSecondary }]}>
                {ticket.category} · {ticket.location}
              </Text>

              <View
                style={{
                  flexDirection: 'row',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  flexWrap: 'wrap',
                  gap: 8,
                }}
              >
                <Text style={[captionStyle, { color: c.textTertiary }]}>
                  {s.complaints.estimatePrefix}: {ticket.estimate[lang]}
                </Text>
                {ticket.linkedIncidentId ? (
                  <View
                    style={{
                      flexDirection: 'row',
                      alignItems: 'center',
                      gap: 4,
                      backgroundColor: c.infoBg,
                      borderRadius: radius.pill,
                      paddingHorizontal: 8,
                      paddingVertical: 2,
                    }}
                  >
                    <AppIcon name="info" size={13} color={c.info} />
                    <Text style={[captionStyle, { color: c.info, fontWeight: '600' }]}>
                      {s.complaints.linkedNote} {ticket.linkedIncidentId.slice(-8)}
                    </Text>
                  </View>
                ) : null}
              </View>

              {ticket.restricted ? (
                <RestrictedNotice
                  text={s.complaints.restrictedNote}
                  c={c}
                  lang={lang}
                  scale={scale}
                  style={{ marginTop: 4 }}
                />
              ) : null}

              {ticket.status === 'resolved' && ticket.proposedFix ? (
                <Pressable
                  onPress={(e) => {
                    if (Platform.OS === 'web' && e?.stopPropagation) e.stopPropagation();
                    onReviewResolution(ticket);
                  }}
                  accessibilityRole="button"
                  style={{
                    flexDirection: 'row',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    backgroundColor: c.primaryContainer,
                    borderRadius: radius.input,
                    paddingHorizontal: space.md,
                    paddingVertical: 10,
                    minHeight: 48,
                    marginTop: 4,
                  }}
                >
                  <Text style={[labelStyle, { color: c.onPrimaryContainer }]}>
                    {s.complaints.tapReview}
                  </Text>
                  <AppIcon name="chevronRight" size={18} color={c.onPrimaryContainer} />
                </Pressable>
              ) : null}
            </Pressable>
          ))
        )}
      </ScrollView>
    </View>
  );
};
