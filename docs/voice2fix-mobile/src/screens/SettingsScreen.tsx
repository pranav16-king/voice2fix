import React, { useState } from 'react';
import { Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { AppIcon } from '../components/AppIcon';
import { FilterChip, RestrictedNotice, VButton } from '../components/DesignSystem';
import type { AppStrings } from '../i18n/strings';
import type { ColorTokens, FontScaleOption, LangCode, ThemePref } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';

export interface SettingsScreenProps {
  themePref: ThemePref;
  onChangeTheme: (pref: ThemePref) => void;
  lang: LangCode;
  onChangeLang: (lang: LangCode) => void;
  scale: FontScaleOption;
  onChangeScale: (scale: FontScaleOption) => void;
  onOpenWhatsAppModal: () => void;
  c: ColorTokens;
  s: AppStrings;
}

export const SettingsScreen: React.FC<SettingsScreenProps> = ({
  themePref,
  onChangeTheme,
  lang,
  onChangeLang,
  scale,
  onChangeScale,
  onOpenWhatsAppModal,
  c,
  s,
}) => {
  const [pushEnabled, setPushEnabled] = useState(true);
  const [waEnabled, setWaEnabled] = useState(true);
  const [emailEnabled, setEmailEnabled] = useState(false);

  const labelStyle = getTypeStyle('label', lang, scale);
  const bodyStyle = getTypeStyle('body', lang, scale);
  const bodyS = getTypeStyle('bodyS', lang, scale);

  const themeOpts: { id: ThemePref; label: string; icon: 'phone' | 'sun' | 'moon' }[] = [
    { id: 'system', label: s.settings.themeSystem, icon: 'phone' },
    { id: 'light', label: s.settings.themeLight, icon: 'sun' },
    { id: 'dark', label: s.settings.themeDark, icon: 'moon' },
  ];

  const langOpts: { id: LangCode; label: string }[] = [
    { id: 'en', label: 'English' },
    { id: 'hi', label: 'हिंदी' },
    { id: 'mr', label: 'मराठी' },
  ];

  const scaleOpts: FontScaleOption[] = [1, 1.3, 2];

  return (
    <ScrollView
      style={{ flex: 1, minHeight: 0, backgroundColor: c.bg }}
      contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: space.xxl }}
      showsVerticalScrollIndicator={false}
    >
      {/* Theme Segmented Control (48dp height) */}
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
        <Text style={[labelStyle, { color: c.text }]}>{s.settings.appearance}</Text>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
          {themeOpts.map((opt) => (
            <FilterChip
              key={opt.id}
              label={opt.label}
              icon={opt.icon}
              selected={themePref === opt.id}
              onPress={() => onChangeTheme(opt.id)}
              c={c}
              lang={lang}
              scale={scale}
            />
          ))}
        </View>
      </View>

      {/* Language Selector */}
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
        <Text style={[labelStyle, { color: c.text }]}>{s.settings.language}</Text>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
          {langOpts.map((opt) => (
            <FilterChip
              key={opt.id}
              label={opt.label}
              selected={lang === opt.id}
              onPress={() => onChangeLang(opt.id)}
              c={c}
              lang={lang}
              scale={scale}
            />
          ))}
        </View>
      </View>

      {/* Text Size Preview (Accessibility QA 100 / 130 / 200%) */}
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
        <Text style={[labelStyle, { color: c.text }]}>{s.settings.fontScale}</Text>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
          {scaleOpts.map((sc) => (
            <FilterChip
              key={sc}
              label={`${Math.round(sc * 100)}%`}
              selected={scale === sc}
              onPress={() => onChangeScale(sc)}
              c={c}
              lang={lang}
              scale={scale}
            />
          ))}
        </View>
      </View>

      {/* Notification channels + Quiet hours (>= 48dp rows) */}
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
        <Text style={[labelStyle, { color: c.text, marginBottom: 4 }]}>{s.settings.channels}</Text>

        <ToggleRow label={s.settings.push} value={pushEnabled} onChange={setPushEnabled} c={c} lang={lang} scale={scale} />
        <View style={{ height: 1, backgroundColor: c.borderSubtle }} />
        <ToggleRow label={s.settings.whatsapp} value={waEnabled} onChange={setWaEnabled} c={c} lang={lang} scale={scale} />
        <View style={{ height: 1, backgroundColor: c.borderSubtle }} />
        <ToggleRow label={s.settings.email} value={emailEnabled} onChange={setEmailEnabled} c={c} lang={lang} scale={scale} />
        <View style={{ height: 1, backgroundColor: c.borderSubtle }} />

        <View style={{ minHeight: 52, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 6 }}>
          <View style={{ flex: 1 }}>
            <Text style={[bodyStyle, { color: c.text }]}>{s.settings.quietHours}</Text>
            <Text style={[bodyS, { color: c.textSecondary }]}>{s.settings.quietHoursSub}</Text>
          </View>
        </View>
      </View>

      {/* Connect WhatsApp */}
      <Pressable
        onPress={onOpenWhatsAppModal}
        accessibilityRole="button"
        style={({ pressed }) => [
          {
            backgroundColor: c.surface,
            borderRadius: radius.card,
            borderWidth: 1.5,
            borderColor: c.borderStrong,
            padding: space.lg,
            flexDirection: 'row',
            alignItems: 'center',
            gap: space.md,
            minHeight: 72,
            opacity: pressed ? 0.85 : 1,
          },
          Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
        ]}
      >
        <View
          style={{
            width: 44,
            height: 44,
            borderRadius: 22,
            backgroundColor: c.successBg,
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <AppIcon name="whatsapp" size={22} color={c.success} />
        </View>
        <View style={{ flex: 1 }}>
          <Text style={[bodyStyle, { color: c.text, fontWeight: '600' }]}>
            {s.settings.connectWhatsapp}
          </Text>
          <Text style={[bodyS, { color: c.textSecondary }]}>{s.settings.connectSub}</Text>
        </View>
        <AppIcon name="chevronRight" size={20} color={c.textTertiary} />
      </Pressable>

      {/* Privacy Notice (Calm Info style per §12) */}
      <RestrictedNotice text={s.settings.privacySub} c={c} lang={lang} scale={scale} />

      <VButton
        label={s.settings.help}
        variant="secondary"
        icon="user"
        fullWidth
        onPress={onOpenWhatsAppModal}
        c={c}
        lang={lang}
        scale={scale}
      />
    </ScrollView>
  );
};

const ToggleRow: React.FC<{
  label: string;
  value: boolean;
  onChange: (v: boolean) => void;
  c: ColorTokens;
  lang: LangCode;
  scale: FontScaleOption;
}> = ({ label, value, onChange, c, lang, scale }) => (
  <Pressable
    onPress={() => onChange(!value)}
    accessibilityRole="switch"
    accessibilityState={{ checked: value }}
    accessibilityLabel={label}
    style={({ pressed }) => [
      {
        minHeight: 52,
        flexDirection: 'row',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 12,
        opacity: pressed ? 0.85 : 1,
      },
      Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
    ]}
  >
    <Text style={[getTypeStyle('body', lang, scale), { color: c.text, flex: 1 }]}>{label}</Text>
    <View
      style={{
        width: 50,
        height: 30,
        borderRadius: 15,
        backgroundColor: value ? c.primary : c.surface2,
        borderWidth: value ? 0 : 1.5,
        borderColor: c.borderStrong,
        paddingHorizontal: 4,
        flexDirection: 'row',
        alignItems: 'center',
        justifyContent: value ? 'flex-end' : 'flex-start',
      }}
    >
      <View
        style={{
          width: 22,
          height: 22,
          borderRadius: 11,
          backgroundColor: value ? c.onPrimary : c.textSecondary,
        }}
      />
    </View>
  </Pressable>
);
