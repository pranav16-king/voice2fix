import React, { useState } from 'react';
import { Image, Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { AppBar } from '../components/AppBar';
import { AppIcon, type IconName } from '../components/AppIcon';
import { AIHintChip, VButton } from '../components/DesignSystem';
import type { DraftData } from '../data/demoData';
import type { AppStrings } from '../i18n/strings';
import type { ColorTokens, FontScaleOption, LangCode, ThemeMode } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';

export interface EvidenceScreenProps {
  draft: DraftData;
  c: ColorTokens;
  mode: ThemeMode;
  lang: LangCode;
  scale: FontScaleOption;
  s: AppStrings;
  onBack: () => void;
  onOpenLang: () => void;
  onAddDemoPhoto: () => void;
  onRemovePhoto: (id: string) => void;
}

export const EvidenceScreen: React.FC<EvidenceScreenProps> = ({
  draft,
  c,
  mode,
  lang,
  scale,
  s,
  onBack,
  onOpenLang,
  onAddDemoPhoto,
  onRemovePhoto,
}) => {
  const [selectedSource, setSelectedSource] = useState<'camera' | 'gallery' | 'scan' | 'gps'>('camera');
  const [selectedPhotoIdx, setSelectedPhotoIdx] = useState(0);
  const [rotationDeg, setRotationDeg] = useState(0);
  const [enhanced, setEnhanced] = useState(false);
  const [compressed, setCompressed] = useState(true);
  const [cropped, setCropped] = useState(false);

  const labelStyle = getTypeStyle('label', lang, scale);
  const bodyS = getTypeStyle('bodyS', lang, scale);
  const captionStyle = getTypeStyle('caption', lang, scale);

  const activePhoto = draft.photos[Math.min(selectedPhotoIdx, Math.max(0, draft.photos.length - 1))];

  const captureModes: { id: 'camera' | 'gallery' | 'scan' | 'gps'; icon: IconName; label: string }[] = [
    { id: 'camera', icon: 'camera', label: s.evidence.camera },
    { id: 'gallery', icon: 'gallery', label: s.evidence.gallery },
    { id: 'scan', icon: 'doc', label: s.evidence.scan },
    { id: 'gps', icon: 'pin', label: s.evidence.gps },
  ];

  const tools: { id: string; icon: IconName; label: string; active: boolean; danger?: boolean; onPress: () => void }[] = [
    { id: 'crop', icon: 'crop', label: s.evidence.crop, active: cropped, onPress: () => setCropped((v) => !v) },
    { id: 'enhance', icon: 'sliders', label: s.evidence.enhance, active: enhanced, onPress: () => setEnhanced((v) => !v) },
    { id: 'rotate', icon: 'rotate', label: s.evidence.rotate, active: rotationDeg !== 0, onPress: () => setRotationDeg((d) => (d + 90) % 360) },
    { id: 'compress', icon: 'compress', label: s.evidence.compress, active: compressed, onPress: () => setCompressed((v) => !v) },
    {
      id: 'remove',
      icon: 'trash',
      label: s.evidence.remove,
      active: false,
      danger: true,
      onPress: () => {
        if (activePhoto) {
          onRemovePhoto(activePhoto.id);
          setSelectedPhotoIdx(0);
        }
      },
    },
  ];

  return (
    <View style={{ flex: 1, minHeight: 0, backgroundColor: c.bg }}>
      <AppBar
        title={s.evidence.title}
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
        {/* 1. Capture Sources */}
        <View style={{ gap: space.sm }}>
          <Text style={[labelStyle, { color: c.text }]}>{s.evidence.captureSection}</Text>
          <View style={{ flexDirection: 'row', gap: space.sm }}>
            {captureModes.map((m) => {
              const active = selectedSource === m.id;
              return (
                <Pressable
                  key={m.id}
                  onPress={() => {
                    setSelectedSource(m.id);
                    if (m.id === 'gallery' || m.id === 'camera') {
                      onAddDemoPhoto();
                    }
                  }}
                  accessibilityRole="button"
                  accessibilityState={{ selected: active }}
                  style={({ pressed }) => [
                    {
                      flex: 1,
                      minHeight: 72,
                      borderRadius: radius.input,
                      backgroundColor: active ? c.primaryContainer : c.surface,
                      borderWidth: active ? 2 : 1.5,
                      borderColor: active ? c.primary : c.borderStrong,
                      padding: 8,
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: 6,
                      opacity: pressed ? 0.85 : 1,
                    },
                    Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
                  ]}
                >
                  <AppIcon name={m.icon} size={22} color={active ? c.onPrimaryContainer : c.text} />
                  <Text
                    style={[
                      captionStyle,
                      {
                        color: active ? c.onPrimaryContainer : c.text,
                        fontWeight: '600',
                        textAlign: 'center',
                      },
                    ]}
                  >
                    {m.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </View>

        {/* 2. Preview & Thumbnails */}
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
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
            <Text style={[labelStyle, { color: c.text }]}>
              {s.evidence.previewSection} ({draft.photos.length}/5)
            </Text>
            {activePhoto ? (
              <Text style={[captionStyle, { color: c.textTertiary, fontVariant: ['tabular-nums'] }]}>
                {activePhoto.name} · {compressed ? activePhoto.sizeLabel : 'Original'}
              </Text>
            ) : null}
          </View>

          {activePhoto ? (
            <View
              style={{
                width: '100%',
                aspectRatio: 4 / 3,
                borderRadius: 12,
                overflow: 'hidden',
                backgroundColor: c.surface2,
                borderWidth: 1,
                borderColor: c.border,
                position: 'relative',
              }}
            >
              <Image
                source={{ uri: activePhoto.uri }}
                resizeMode={cropped ? 'cover' : 'cover'}
                style={{
                  width: '100%',
                  height: '100%',
                  opacity: mode === 'dark' ? 0.9 : 1,
                  transform: [
                    { rotate: `${rotationDeg}deg` },
                    { scale: cropped ? 1.12 : 1 },
                  ],
                }}
              />
              {/* GPS & EXIF privacy badge overlay using token surface */}
              <View
                style={{
                  position: 'absolute',
                  left: 8,
                  bottom: 8,
                  flexDirection: 'row',
                  flexWrap: 'wrap',
                  alignItems: 'center',
                  gap: 6,
                }}
              >
                <View
                  style={{
                    flexDirection: 'row',
                    alignItems: 'center',
                    gap: 6,
                    backgroundColor: c.surface,
                    borderColor: c.border,
                    borderWidth: 1,
                    borderRadius: radius.pill,
                    paddingHorizontal: 10,
                    paddingVertical: 4,
                  }}
                >
                  <AppIcon name="lock" size={14} color={c.info} />
                  <Text style={[captionStyle, { color: c.text, fontWeight: '600' }]}>EXIF stripped</Text>
                </View>
                {enhanced ? (
                  <View
                    style={{
                      backgroundColor: c.primaryContainer,
                      borderColor: c.primary,
                      borderWidth: 1,
                      borderRadius: radius.pill,
                      paddingHorizontal: 10,
                      paddingVertical: 4,
                    }}
                  >
                    <Text style={[captionStyle, { color: c.onPrimaryContainer, fontWeight: '600' }]}>
                      {s.evidence.enhance} ✓
                    </Text>
                  </View>
                ) : null}
              </View>
            </View>
          ) : (
            <View
              style={{
                height: 120,
                borderRadius: 12,
                backgroundColor: c.surface2,
                alignItems: 'center',
                justifyContent: 'center',
                gap: 8,
              }}
            >
              <AppIcon name="gallery" size={28} color={c.textTertiary} />
              <Text style={[bodyS, { color: c.textSecondary }]}>Tap Camera or Gallery to add a photo</Text>
            </View>
          )}

          {/* 72x72 thumbnail strip */}
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
            {draft.photos.map((photo, idx) => {
              const selected = idx === selectedPhotoIdx;
              return (
                <Pressable
                  key={photo.id}
                  onPress={() => setSelectedPhotoIdx(idx)}
                  accessibilityRole="button"
                  accessibilityLabel={`Select photo ${idx + 1}`}
                  style={{
                    width: 72,
                    height: 72,
                    borderRadius: 12,
                    overflow: 'hidden',
                    borderWidth: selected ? 2 : 1,
                    borderColor: selected ? c.primary : c.border,
                  }}
                >
                  <Image
                    source={{ uri: photo.uri }}
                    style={{ width: '100%', height: '100%', opacity: mode === 'dark' ? 0.9 : 1 }}
                  />
                </Pressable>
              );
            })}
            <Pressable
              onPress={onAddDemoPhoto}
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
                gap: 2,
              }}
            >
              <AppIcon name="plus" size={20} color={c.primary} />
              <Text style={[captionStyle, { color: c.primary, fontWeight: '600' }]}>+ Add</Text>
            </Pressable>
          </View>

          {/* 3. Image Actions (Crop, Enhance, Rotate, Compress, Remove) */}
          <View style={{ gap: 6 }}>
            <Text style={[captionStyle, { color: c.textTertiary }]}>{s.evidence.actionsSection}</Text>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {tools.map((t) => (
                <Pressable
                  key={t.id}
                  onPress={t.onPress}
                  accessibilityRole="button"
                  accessibilityState={{ selected: t.active }}
                  style={({ pressed }) => [
                    {
                      minHeight: 48,
                      minWidth: 64,
                      flexGrow: 1,
                      borderRadius: radius.input,
                      backgroundColor: t.danger
                        ? c.dangerBg
                        : t.active
                          ? c.primaryContainer
                          : c.surface2,
                      borderWidth: 1.5,
                      borderColor: t.danger ? c.danger : t.active ? c.primary : c.borderStrong,
                      paddingHorizontal: 8,
                      paddingVertical: 6,
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: 4,
                      opacity: pressed ? 0.8 : 1,
                    },
                    Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
                  ]}
                >
                  <AppIcon
                    name={t.icon}
                    size={18}
                    color={t.danger ? c.danger : t.active ? c.onPrimaryContainer : c.text}
                  />
                  <Text
                    style={[
                      captionStyle,
                      {
                        color: t.danger ? c.danger : t.active ? c.onPrimaryContainer : c.text,
                        fontWeight: '600',
                      },
                    ]}
                  >
                    {t.label}
                  </Text>
                </Pressable>
              ))}
            </View>
          </View>
        </View>

        {/* 4. AI Vision Verification Card (Explicit Unverified Label per Skill §12) */}
        {activePhoto ? (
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
              <Text style={[labelStyle, { color: c.text }]}>{s.evidence.aiVisionTitle}</Text>
              <AIHintChip label={s.chat.aiLabel} c={c} lang={lang} scale={scale} />
            </View>

            <View style={{ flexDirection: 'row', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
              <Text style={[bodyS, { color: c.textSecondary }]}>
                {s.evidence.detected}: <Text style={{ color: c.text, fontWeight: '600' }}>{activePhoto.detected}</Text>
              </Text>
              <Text style={[bodyS, { color: c.textSecondary, fontVariant: ['tabular-nums'] }]}>
                {s.evidence.confidence}: <Text style={{ color: c.text, fontWeight: '600' }}>{activePhoto.confidence}</Text>
              </Text>
            </View>
            <Text style={[bodyS, { color: c.textSecondary }]}>
              {s.evidence.severity}: <Text style={{ color: c.text, fontWeight: '600' }}>{activePhoto.severity}</Text>
            </Text>

            <View
              style={{
                flexDirection: 'row',
                alignItems: 'center',
                gap: 8,
                backgroundColor: c.infoBg,
                borderRadius: radius.input,
                padding: 10,
                marginTop: 4,
              }}
            >
              <AppIcon name="info" size={16} color={c.info} />
              <Text style={[captionStyle, { color: c.info, fontWeight: '500', flex: 1 }]}>
                {s.evidence.exifNote}
              </Text>
            </View>
          </View>
        ) : null}

        {/* 5. Modified Fields + Draft Version History */}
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
          <Text style={[labelStyle, { color: c.text }]}>{s.evidence.diffTitle}</Text>
          <View style={{ flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
            <Text style={[bodyS, { color: c.textSecondary }]}>{s.chat.location}:</Text>
            <View style={{ backgroundColor: c.surface2, borderRadius: 8, paddingHorizontal: 8, paddingVertical: 4 }}>
              <Text style={[bodyS, { color: c.textTertiary }]}>Gate 2</Text>
            </View>
            <Text style={[bodyS, { color: c.textSecondary }]}>→</Text>
            <View style={{ backgroundColor: c.primaryContainer, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 4 }}>
              <Text style={[bodyS, { color: c.onPrimaryContainer, fontWeight: '600' }]}>Gate 4</Text>
            </View>
          </View>

          <View style={{ height: 1, backgroundColor: c.borderSubtle }} />

          <Text style={[labelStyle, { color: c.text }]}>{s.evidence.historyTitle}</Text>
          <View style={{ gap: space.sm }}>
            {draft.versions.map((ver) => {
              const label = lang === 'mr' ? ver.labelMr : lang === 'hi' ? ver.labelHi : ver.labelEn;
              const isLatest = ver.version === draft.version;
              return (
                <View key={ver.version} style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                  <View
                    style={{
                      width: 28,
                      height: 28,
                      borderRadius: 14,
                      backgroundColor: isLatest ? c.primary : c.surface2,
                      borderWidth: 1.5,
                      borderColor: isLatest ? c.accent : c.borderStrong,
                      alignItems: 'center',
                      justifyContent: 'center',
                    }}
                  >
                    <Text
                      style={[
                        captionStyle,
                        { color: isLatest ? c.onPrimary : c.text, fontWeight: '700' },
                      ]}
                    >
                      v{ver.version}
                    </Text>
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={[bodyS, { color: c.text, fontWeight: isLatest ? '600' : '400' }]}>
                      {label}
                    </Text>
                    <Text style={[captionStyle, { color: c.textTertiary, fontVariant: ['tabular-nums'] }]}>
                      {ver.time}
                    </Text>
                  </View>
                </View>
              );
            })}
          </View>
        </View>
      </ScrollView>

      <View
        style={{
          backgroundColor: c.surface,
          borderTopWidth: 1,
          borderTopColor: c.borderSubtle,
          padding: space.lg,
        }}
      >
        <VButton
          label={s.evidence.doneBtn}
          variant="primary"
          icon="check"
          fullWidth
          onPress={onBack}
          c={c}
          lang={lang}
          scale={scale}
        />
      </View>
    </View>
  );
};
