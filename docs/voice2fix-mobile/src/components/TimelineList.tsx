import React from 'react';
import { Text, View } from 'react-native';
import { AppIcon } from './AppIcon';
import type { ActorType, TimelineStep } from '../data/demoData';
import type { AppStrings } from '../i18n/strings';
import type { ColorTokens, FontScaleOption, LangCode } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';

export interface TimelineListProps {
  steps: TimelineStep[];
  c: ColorTokens;
  lang: LangCode;
  scale: FontScaleOption;
  s: AppStrings;
}

export const TimelineList: React.FC<TimelineListProps> = ({ steps, c, lang, scale, s }) => {
  const bodyStyle = getTypeStyle('body', lang, scale);
  const bodyS = getTypeStyle('bodyS', lang, scale);
  const captionStyle = getTypeStyle('caption', lang, scale);

  const actorMeta: Record<ActorType, { icon: 'bot' | 'user' | 'citizen'; label: string }> = {
    AI_SYSTEM: { icon: 'bot', label: s.detail.actorAI },
    HUMAN: { icon: 'user', label: s.detail.actorHuman },
    CITIZEN: { icon: 'citizen', label: s.detail.actorCitizen },
  };

  return (
    <View style={{ gap: 0 }}>
      {steps.map((step, idx) => {
        const isLast = idx === steps.length - 1;
        const actor = actorMeta[step.actor];

        return (
          <View key={step.id} style={{ flexDirection: 'row', gap: space.md }}>
            {/* Vertical indicator rail */}
            <View style={{ width: 22, alignItems: 'center' }}>
              <View style={{ height: 6 }} />
              {step.state === 'current' ? (
                <View
                  style={{
                    width: 20,
                    height: 20,
                    borderRadius: 10,
                    borderWidth: 4,
                    borderColor: c.accent,
                    backgroundColor: c.primary,
                  }}
                />
              ) : step.state === 'done' ? (
                <View
                  style={{
                    width: 12,
                    height: 12,
                    borderRadius: 6,
                    backgroundColor: c.primary,
                  }}
                />
              ) : (
                <View
                  style={{
                    width: 12,
                    height: 12,
                    borderRadius: 6,
                    backgroundColor: c.bg,
                    borderWidth: 1.5,
                    borderColor: c.borderStrong,
                  }}
                />
              )}

              {!isLast ? (
                <View
                  style={{
                    width: 2,
                    flex: 1,
                    minHeight: 36,
                    backgroundColor: step.state === 'done' ? c.primary : c.border,
                    marginVertical: 4,
                  }}
                />
              ) : null}
            </View>

            {/* Step content */}
            <View style={{ flex: 1, paddingBottom: isLast ? 4 : space.lg, gap: 4 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                <Text style={[bodyStyle, { color: c.text, fontWeight: '600', flexShrink: 1 }]}>
                  {step.title[lang]}
                </Text>
                <Text style={[captionStyle, { color: c.textTertiary, fontVariant: ['tabular-nums'] }]}>
                  {step.time}
                </Text>
              </View>

              <View
                style={{
                  alignSelf: 'flex-start',
                  flexDirection: 'row',
                  alignItems: 'center',
                  gap: 5,
                  backgroundColor: step.actor === 'AI_SYSTEM' ? c.aiBg : c.surface2,
                  borderRadius: radius.pill,
                  paddingHorizontal: 8,
                  paddingVertical: 2,
                }}
              >
                <AppIcon
                  name={actor.icon}
                  size={13}
                  color={step.actor === 'AI_SYSTEM' ? c.aiText : c.textSecondary}
                />
                <Text
                  style={[
                    captionStyle,
                    {
                      color: step.actor === 'AI_SYSTEM' ? c.aiText : c.textSecondary,
                      fontWeight: '600',
                    },
                  ]}
                >
                  {actor.label}
                </Text>
              </View>

              <Text style={[bodyS, { color: c.textSecondary }]}>{step.note[lang]}</Text>
            </View>
          </View>
        );
      })}
    </View>
  );
};
