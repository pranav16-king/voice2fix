import React, { useState } from 'react';
import { Image, Platform, Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import { AppBar } from '../components/AppBar';
import { AppIcon } from '../components/AppIcon';
import { AIHintChip, FilterChip, VButton } from '../components/DesignSystem';
import type { DraftData, UrgencyLevel } from '../data/demoData';
import type { AppStrings } from '../i18n/strings';
import type { ColorTokens, FontScaleOption, LangCode, ThemeMode } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';

export interface ManualEditScreenProps {
  draft: DraftData;
  c: ColorTokens;
  mode: ThemeMode;
  lang: LangCode;
  scale: FontScaleOption;
  s: AppStrings;
  onBack: () => void;
  onOpenLang: () => void;
  onOpenEvidence: () => void;
  onOpenPolish: () => void;
  onSave: (patch: { category: string; location: string; urgency: UrgencyLevel; description: string }) => void;
}

const CATEGORIES = [
  'Roads › Potholes',
  'Water Supply › Pipeline Leakage',
  'Electricity › Streetlight',
  'Sanitation › Waste Collection',
];

export const ManualEditScreen: React.FC<ManualEditScreenProps> = ({
  draft,
  c,
  mode,
  lang,
  scale,
  s,
  onBack,
  onOpenLang,
  onOpenEvidence,
  onOpenPolish,
  onSave,
}) => {
  const [categoryIdx, setCategoryIdx] = useState(() => {
    const idx = CATEGORIES.indexOf(draft.category);
    return idx >= 0 ? idx : 0;
  });
  const [location, setLocation] = useState(draft.location);
  const [urgency, setUrgency] = useState<UrgencyLevel>(draft.urgency);
  const [description, setDescription] = useState(
    lang === 'en' ? draft.descriptionEn : draft.descriptionOriginal,
  );
  const [locationError, setLocationError] = useState(false);

  const labelStyle = getTypeStyle('label', lang, scale);
  const bodyStyle = getTypeStyle('body', lang, scale);
  const bodyS = getTypeStyle('bodyS', lang, scale);
  const captionStyle = getTypeStyle('caption', lang, scale);

  const handleSave = () => {
    if (!location.trim()) {
      setLocationError(true);
      return;
    }
    onSave({
      category: CATEGORIES[categoryIdx],
      location: location.trim(),
      urgency,
      description: description.trim(),
    });
  };

  return (
    <View style={{ flex: 1, minHeight: 0, backgroundColor: c.bg }}>
      <AppBar
        title={s.manualEdit.title}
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
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
          <AIHintChip label={s.chat.aiLabel} c={c} lang={lang} scale={scale} />
          <Text style={[captionStyle, { color: c.textTertiary, fontVariant: ['tabular-nums'] }]}>
            {draft.id} · v{draft.version}
          </Text>
        </View>

        {/* Category selector (borderStrong 1.5 dp) */}
        <View style={{ gap: 6 }}>
          <Text style={[labelStyle, { color: c.text }]}>{s.manualEdit.categoryLabel}</Text>
          <Pressable
            onPress={() => setCategoryIdx((i) => (i + 1) % CATEGORIES.length)}
            accessibilityRole="button"
            accessibilityLabel={`${s.manualEdit.categoryLabel}: ${CATEGORIES[categoryIdx]}. Tap to change.`}
            style={({ pressed }) => [
              {
                minHeight: 56,
                borderRadius: radius.input,
                backgroundColor: c.surface2,
                borderWidth: 1.5,
                borderColor: c.borderStrong,
                paddingHorizontal: space.lg,
                flexDirection: 'row',
                alignItems: 'center',
                justifyContent: 'space-between',
                opacity: pressed ? 0.85 : 1,
              },
              Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
            ]}
          >
            <Text style={[bodyStyle, { color: c.text, flex: 1 }]}>{CATEGORIES[categoryIdx]}</Text>
            <AppIcon name="chevronDown" size={20} color={c.textSecondary} />
          </Pressable>
        </View>

        {/* Location text input (height 56, 1.5 dp borderStrong) */}
        <View style={{ gap: 6 }}>
          <Text style={[labelStyle, { color: c.text }]}>{s.manualEdit.locationLabel}</Text>
          <View
            style={{
              minHeight: 56,
              borderRadius: radius.input,
              backgroundColor: c.surface2,
              borderWidth: 1.5,
              borderColor: locationError ? c.danger : c.borderStrong,
              paddingHorizontal: space.lg,
              flexDirection: 'row',
              alignItems: 'center',
              gap: space.sm,
            }}
          >
            <TextInput
              value={location}
              onChangeText={(t) => {
                setLocation(t);
                if (locationError && t.trim()) setLocationError(false);
              }}
              accessibilityLabel={s.manualEdit.locationLabel}
              style={[
                bodyStyle,
                {
                  flex: 1,
                  color: c.text,
                  paddingVertical: 12,
                  ...(Platform.OS === 'web' ? ({ outlineStyle: 'none' } as any) : {}),
                },
              ]}
            />
            <Pressable
              onPress={() => setLocation('Vishnupuri, near Gate 4')}
              accessibilityRole="button"
              accessibilityLabel="Use Gate 4 landmark"
              style={{ width: 48, height: 48, alignItems: 'center', justifyContent: 'center' }}
            >
              <AppIcon name="pin" size={20} color={c.primary} />
            </Pressable>
          </View>
          {locationError ? (
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
              <AppIcon name="warning" size={14} color={c.danger} />
              <Text style={[captionStyle, { color: c.danger }]}>Location is required</Text>
            </View>
          ) : draft.previousLocation ? (
            <Text style={[captionStyle, { color: c.primary }]}>{s.manualEdit.locationHelper}</Text>
          ) : null}
        </View>

        {/* Urgency segmented chips (>= 48 dp touch target) */}
        <View style={{ gap: 6 }}>
          <Text style={[labelStyle, { color: c.text }]}>{s.manualEdit.urgencyLabel}</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
            <FilterChip
              label={s.manualEdit.urgencyLow}
              selected={urgency === 'low'}
              onPress={() => setUrgency('low')}
              c={c}
              lang={lang}
              scale={scale}
            />
            <FilterChip
              label={s.manualEdit.urgencyMedium}
              selected={urgency === 'medium'}
              onPress={() => setUrgency('medium')}
              c={c}
              lang={lang}
              scale={scale}
            />
            <FilterChip
              label={s.manualEdit.urgencyHigh}
              selected={urgency === 'high'}
              onPress={() => setUrgency('high')}
              c={c}
              lang={lang}
              scale={scale}
            />
          </View>
        </View>

        {/* Problem description textarea + secondary Polish Wording trigger */}
        <View style={{ gap: 8 }}>
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
            <Text style={[labelStyle, { color: c.text }]}>{s.manualEdit.descLabel}</Text>
            <Text style={[captionStyle, { color: c.textTertiary, fontVariant: ['tabular-nums'] }]}>
              {description.length} / 500
            </Text>
          </View>

          <TextInput
            value={description}
            onChangeText={setDescription}
            multiline
            accessibilityLabel={s.manualEdit.descLabel}
            style={[
              bodyStyle,
              {
                minHeight: 112,
                borderRadius: radius.input,
                backgroundColor: c.surface2,
                borderWidth: 1.5,
                borderColor: c.borderStrong,
                padding: space.lg,
                color: c.text,
                textAlignVertical: 'top',
                ...(Platform.OS === 'web' ? ({ outlineStyle: 'none' } as any) : {}),
              },
            ]}
          />

          <VButton
            label={s.manualEdit.improveBtn}
            variant="secondary"
            icon="sparkle"
            onPress={onOpenPolish}
            c={c}
            lang={lang}
            scale={scale}
          />
        </View>

        {/* Missing details */}
        {draft.missingDetails.length > 0 ? (
          <View style={{ gap: 6 }}>
            <Text style={[labelStyle, { color: c.text }]}>{s.manualEdit.missingLabel}</Text>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
              {draft.missingDetails.map((item) => (
                <FilterChip
                  key={item}
                  label={`+ ${item}`}
                  selected={false}
                  onPress={() => setLocation((loc) => `${loc} (Near College Main Gate)`)}
                  c={c}
                  lang={lang}
                  scale={scale}
                />
              ))}
            </View>
          </View>
        ) : null}

        {/* Evidence strip */}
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
            <Text style={[labelStyle, { color: c.text }]}>
              {s.manualEdit.evidenceTitle} ({draft.photos.length}/5)
            </Text>
            <Pressable onPress={onOpenEvidence} accessibilityRole="button" style={{ minHeight: 40, justifyContent: 'center' }}>
              <Text style={[bodyS, { color: c.primary, fontWeight: '600' }]}>{s.manualEdit.manageEvidence}</Text>
            </Pressable>
          </View>

          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm, alignItems: 'center' }}>
            {draft.photos.map((p) => (
              <Image
                key={p.id}
                source={{ uri: p.uri }}
                style={{
                  width: 72,
                  height: 72,
                  borderRadius: 12,
                  opacity: mode === 'dark' ? 0.9 : 1,
                  borderWidth: 1,
                  borderColor: c.border,
                }}
              />
            ))}
            <Pressable
              onPress={onOpenEvidence}
              accessibilityRole="button"
              accessibilityLabel={s.chat.addPhoto}
              style={{
                width: 72,
                height: 72,
                borderRadius: 12,
                borderWidth: 1.5,
                borderStyle: 'dashed',
                borderColor: c.borderStrong,
                backgroundColor: c.surface2,
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <AppIcon name="plus" size={22} color={c.primary} />
            </Pressable>
          </View>
        </View>
      </ScrollView>

      {/* Bottom single filled primary CTA */}
      <View
        style={{
          backgroundColor: c.surface,
          borderTopWidth: 1,
          borderTopColor: c.borderSubtle,
          padding: space.lg,
        }}
      >
        <VButton
          label={s.manualEdit.save}
          variant="primary"
          icon="check"
          fullWidth
          onPress={handleSave}
          c={c}
          lang={lang}
          scale={scale}
        />
      </View>
    </View>
  );
};
