import React from 'react';
import { Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { AppIcon } from './AppIcon';
import { AIHintChip, TabularId, VButton } from './DesignSystem';
import type { DraftData } from '../data/demoData';
import type { AppStrings } from '../i18n/strings';
import { formatStr } from '../i18n/strings';
import type { ColorTokens, FontScaleOption, LangCode, ThemeMode } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';

const getSheetShadow = (mode: ThemeMode) =>
  mode === 'light'
    ? Platform.OS === 'web'
      ? ({ boxShadow: '0 8px 24px rgba(31,27,19,0.16)' } as any)
      : {
          shadowColor: '#1F1B13',
          shadowOpacity: 0.16,
          shadowRadius: 24,
          shadowOffset: { width: 0, height: 8 },
          elevation: 8,
        }
    : { elevation: 0 };

const SheetBackdrop: React.FC<{
  c: ColorTokens;
  mode: ThemeMode;
  onClose: () => void;
  centered?: boolean;
  children: React.ReactNode;
}> = ({ c, onClose, centered = false, children }) => (
  <View
    style={[
      StyleSheet.absoluteFillObject,
      {
        zIndex: 50,
        justifyContent: centered ? 'center' : 'flex-end',
        alignItems: centered ? 'center' : 'stretch',
        padding: centered ? space.lg : 0,
      },
    ]}
  >
    <Pressable
      onPress={onClose}
      accessibilityRole="button"
      accessibilityLabel="Close overlay"
      style={[
        StyleSheet.absoluteFillObject,
        {
          backgroundColor: c.scrim,
        },
      ]}
    />
    {children}
  </View>
);

export const ModifySheet: React.FC<{
  visible: boolean;
  c: ColorTokens;
  mode: ThemeMode;
  lang: LangCode;
  scale: FontScaleOption;
  s: AppStrings;
  onClose: () => void;
  onChooseChat: () => void;
  onChooseManual: () => void;
}> = ({ visible, c, mode, lang, scale, s, onClose, onChooseChat, onChooseManual }) => {
  if (!visible) return null;
  const titleM = getTypeStyle('titleM', lang, scale);
  const bodyStyle = getTypeStyle('body', lang, scale);
  const bodyS = getTypeStyle('bodyS', lang, scale);
  const sheetBg = mode === 'dark' ? c.surface3 : c.surface;

  return (
    <SheetBackdrop c={c} mode={mode} onClose={onClose}>
      <View
        accessibilityRole="menu"
        style={[
          {
            backgroundColor: sheetBg,
            borderTopLeftRadius: radius.sheet,
            borderTopRightRadius: radius.sheet,
            paddingHorizontal: space.lg,
            paddingTop: space.sm,
            paddingBottom: space.xl,
            gap: space.md,
            borderTopWidth: 1,
            borderColor: c.border,
          },
          getSheetShadow(mode),
        ]}
      >
        <View style={{ alignItems: 'center', paddingVertical: 4 }}>
          <View
            style={{
              width: 32,
              height: 4,
              borderRadius: 2,
              backgroundColor: c.borderStrong,
            }}
          />
        </View>

        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
          <View style={{ flex: 1, gap: 2 }}>
            <Text style={[titleM, { color: c.text }]}>{s.modifySheet.title}</Text>
            <Text style={[bodyS, { color: c.textSecondary }]}>{s.modifySheet.subtitle}</Text>
          </View>
          <Pressable
            onPress={onClose}
            accessibilityRole="button"
            accessibilityLabel="Close"
            style={{ width: 48, height: 48, alignItems: 'center', justifyContent: 'center' }}
          >
            <AppIcon name="close" size={20} color={c.textSecondary} />
          </Pressable>
        </View>

        {/* Hick's Law: strictly 2 rows >= 72 dp */}
        <Pressable
          onPress={onChooseChat}
          accessibilityRole="button"
          style={({ pressed }) => [
            {
              minHeight: 72,
              borderRadius: radius.card,
              backgroundColor: c.surface2,
              borderWidth: 1.5,
              borderColor: c.borderStrong,
              padding: space.lg,
              flexDirection: 'row',
              alignItems: 'center',
              gap: space.md,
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
              backgroundColor: c.primaryContainer,
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <AppIcon name="mic" size={22} color={c.onPrimaryContainer} />
          </View>
          <View style={{ flex: 1, gap: 2 }}>
            <Text style={[bodyStyle, { color: c.text, fontWeight: '600' }]}>
              {s.modifySheet.viaChatTitle}
            </Text>
            <Text style={[bodyS, { color: c.textSecondary }]}>{s.modifySheet.viaChatSub}</Text>
          </View>
          <AppIcon name="chevronRight" size={20} color={c.textTertiary} />
        </Pressable>

        <Pressable
          onPress={onChooseManual}
          accessibilityRole="button"
          style={({ pressed }) => [
            {
              minHeight: 72,
              borderRadius: radius.card,
              backgroundColor: c.surface2,
              borderWidth: 1.5,
              borderColor: c.borderStrong,
              padding: space.lg,
              flexDirection: 'row',
              alignItems: 'center',
              gap: space.md,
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
              backgroundColor: c.primaryContainer,
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <AppIcon name="edit" size={22} color={c.onPrimaryContainer} />
          </View>
          <View style={{ flex: 1, gap: 2 }}>
            <Text style={[bodyStyle, { color: c.text, fontWeight: '600' }]}>
              {s.modifySheet.manualTitle}
            </Text>
            <Text style={[bodyS, { color: c.textSecondary }]}>{s.modifySheet.manualSub}</Text>
          </View>
          <AppIcon name="chevronRight" size={20} color={c.textTertiary} />
        </Pressable>
      </View>
    </SheetBackdrop>
  );
};

export const ConfirmSubmitDialog: React.FC<{
  visible: boolean;
  draft: DraftData;
  c: ColorTokens;
  mode: ThemeMode;
  lang: LangCode;
  scale: FontScaleOption;
  s: AppStrings;
  onCancel: () => void;
  onConfirm: () => void;
}> = ({ visible, draft, c, mode, lang, scale, s, onCancel, onConfirm }) => {
  if (!visible) return null;
  const titleM = getTypeStyle('titleM', lang, scale);
  const bodyStyle = getTypeStyle('body', lang, scale);
  const bodyS = getTypeStyle('bodyS', lang, scale);
  const sheetBg = mode === 'dark' ? c.surface3 : c.surface;
  const shouldStackButtons = scale >= 1.3 || lang !== 'en';

  return (
    <SheetBackdrop c={c} mode={mode} onClose={onCancel} centered>
      <View
        accessibilityRole="alert"
        style={[
          {
            width: '100%',
            maxWidth: 320,
            maxHeight: '88%',
            backgroundColor: sheetBg,
            borderRadius: radius.sheet,
            padding: space.lg,
            borderWidth: 1,
            borderColor: c.border,
            gap: space.sm,
          },
          getSheetShadow(mode),
        ]}
      >
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.sm }}>
          <View
            style={{
              width: 40,
              height: 40,
              borderRadius: 20,
              backgroundColor: c.primaryContainer,
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <AppIcon name="check" size={22} color={c.onPrimaryContainer} />
          </View>
          <Text style={[titleM, { color: c.text, flex: 1 }]}>{s.confirmDialog.title}</Text>
        </View>

        <Text style={[bodyStyle, { color: c.textSecondary }]}>{s.confirmDialog.body}</Text>

        {/* Compact check summary */}
        <View
          style={{
            backgroundColor: c.surface2,
            borderRadius: radius.input,
            padding: space.md,
            gap: 6,
            borderWidth: 1,
            borderColor: c.borderSubtle,
          }}
        >
          <SummaryLine icon="pin" text={draft.location} c={c} lang={lang} scale={scale} />
          <SummaryLine
            icon="gallery"
            text={`${draft.photos.length} ${s.chat.photos.toLowerCase()}`}
            c={c}
            lang={lang}
            scale={scale}
          />
          <SummaryLine
            icon="list"
            text={`Draft ${draft.id} · v${draft.version}`}
            c={c}
            lang={lang}
            scale={scale}
          />
        </View>

        <View
          style={{
            flexDirection: 'row',
            alignItems: 'center',
            gap: 8,
            backgroundColor: c.infoBg,
            borderRadius: radius.input,
            padding: 10,
          }}
        >
          <AppIcon name="info" size={16} color={c.info} />
          <Text style={[bodyS, { color: c.info, flex: 1 }]}>
            {formatStr(s.confirmDialog.draftNote, { id: draft.id })}
          </Text>
        </View>

        <View
          style={{
            flexDirection: shouldStackButtons ? 'column-reverse' : 'row',
            justifyContent: 'flex-end',
            gap: space.sm,
            marginTop: 4,
          }}
        >
          <VButton
            label={s.confirmDialog.cancelAction}
            variant="tertiary"
            onPress={onCancel}
            c={c}
            lang={lang}
            scale={scale}
            fullWidth={shouldStackButtons}
          />
          <VButton
            label={s.confirmDialog.confirmAction}
            variant="primary"
            icon="check"
            onPress={onConfirm}
            c={c}
            lang={lang}
            scale={scale}
            fullWidth={shouldStackButtons}
          />
        </View>
      </View>
    </SheetBackdrop>
  );
};

const SummaryLine: React.FC<{
  icon: 'pin' | 'gallery' | 'list';
  text: string;
  c: ColorTokens;
  lang: LangCode;
  scale: FontScaleOption;
}> = ({ icon, text, c, lang, scale }) => (
  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
    <AppIcon name={icon} size={15} color={c.primary} />
    <Text style={[getTypeStyle('bodyS', lang, scale), { color: c.text, flex: 1 }]}>{text}</Text>
  </View>
);

export const PolishCompareSheet: React.FC<{
  visible: boolean;
  yours: string;
  improved: string;
  c: ColorTokens;
  mode: ThemeMode;
  lang: LangCode;
  scale: FontScaleOption;
  s: AppStrings;
  onUseImproved: () => void;
  onKeepMine: () => void;
}> = ({ visible, yours, improved, c, mode, lang, scale, s, onUseImproved, onKeepMine }) => {
  if (!visible) return null;
  const titleM = getTypeStyle('titleM', lang, scale);
  const bodyStyle = getTypeStyle('body', lang, scale);
  const bodyS = getTypeStyle('bodyS', lang, scale);
  const labelStyle = getTypeStyle('label', lang, scale);
  const sheetBg = mode === 'dark' ? c.surface3 : c.surface;

  return (
    <SheetBackdrop c={c} mode={mode} onClose={onKeepMine}>
      <View
        style={[
          {
            backgroundColor: sheetBg,
            borderTopLeftRadius: radius.sheet,
            borderTopRightRadius: radius.sheet,
            paddingHorizontal: space.lg,
            paddingTop: space.sm,
            paddingBottom: space.lg,
            maxHeight: '86%',
            borderTopWidth: 1,
            borderColor: c.border,
          },
          getSheetShadow(mode),
        ]}
      >
        <View style={{ alignItems: 'center', paddingVertical: 4 }}>
          <View style={{ width: 32, height: 4, borderRadius: 2, backgroundColor: c.borderStrong }} />
        </View>

        <ScrollView showsVerticalScrollIndicator={false} contentContainerStyle={{ gap: 10, paddingBottom: 4 }}>
          <View style={{ gap: 6 }}>
            <Text style={[titleM, { color: c.text }]}>{s.manualEdit.polishTitle}</Text>
            <AIHintChip label={s.manualEdit.polishSameFacts} c={c} lang={lang} scale={scale} />
          </View>

          <View
            style={{
              backgroundColor: c.surface2,
              borderRadius: radius.card,
              padding: 12,
              borderWidth: 1,
              borderColor: c.border,
              gap: 4,
            }}
          >
            <Text style={[labelStyle, { color: c.textTertiary }]}>{s.manualEdit.polishYours}</Text>
            <Text style={[bodyStyle, { color: c.textSecondary }]}>{yours}</Text>
          </View>

          <View
            style={{
              backgroundColor: c.primaryContainer,
              borderRadius: radius.card,
              padding: 12,
              borderWidth: 1.5,
              borderColor: c.primary,
              gap: 4,
            }}
          >
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
              <AppIcon name="sparkle" size={16} color={c.onPrimaryContainer} />
              <Text style={[labelStyle, { color: c.onPrimaryContainer }]}>{s.manualEdit.polishImproved}</Text>
            </View>
            <Text style={[bodyStyle, { color: c.onPrimaryContainer, fontWeight: '500' }]}>{improved}</Text>
          </View>

          <View style={{ gap: 8, marginTop: 2 }}>
            <VButton
              label={s.manualEdit.useImproved}
              variant="primary"
              icon="check"
              fullWidth
              onPress={onUseImproved}
              c={c}
              lang={lang}
              scale={scale}
            />
            <VButton
              label={s.manualEdit.keepMine}
              variant="secondary"
              fullWidth
              onPress={onKeepMine}
              c={c}
              lang={lang}
              scale={scale}
            />
          </View>
        </ScrollView>
      </View>
    </SheetBackdrop>
  );
};

export const LanguageSheet: React.FC<{
  visible: boolean;
  currentLang: LangCode;
  c: ColorTokens;
  mode: ThemeMode;
  scale: FontScaleOption;
  onSelect: (lang: LangCode) => void;
  onClose: () => void;
}> = ({ visible, currentLang, c, mode, scale, onSelect, onClose }) => {
  if (!visible) return null;
  const titleM = getTypeStyle('titleM', currentLang, scale);
  const bodyStyle = getTypeStyle('body', currentLang, scale);
  const sheetBg = mode === 'dark' ? c.surface3 : c.surface;

  const opts: { code: LangCode; name: string; native: string }[] = [
    { code: 'mr', name: 'Marathi', native: 'मराठी (मर)' },
    { code: 'hi', name: 'Hindi', native: 'हिंदी (हिं)' },
    { code: 'en', name: 'English', native: 'English (EN)' },
  ];

  return (
    <SheetBackdrop c={c} mode={mode} onClose={onClose}>
      <View
        style={[
          {
            backgroundColor: sheetBg,
            borderTopLeftRadius: radius.sheet,
            borderTopRightRadius: radius.sheet,
            paddingHorizontal: space.lg,
            paddingTop: space.sm,
            paddingBottom: space.xl,
            gap: space.sm,
            borderTopWidth: 1,
            borderColor: c.border,
          },
          getSheetShadow(mode),
        ]}
      >
        <View style={{ alignItems: 'center', paddingVertical: 4 }}>
          <View style={{ width: 32, height: 4, borderRadius: 2, backgroundColor: c.borderStrong }} />
        </View>
        <Text style={[titleM, { color: c.text, marginBottom: 4 }]}>Language / भाषा</Text>
        {opts.map((o) => {
          const active = o.code === currentLang;
          return (
            <Pressable
              key={o.code}
              onPress={() => {
                onSelect(o.code);
                onClose();
              }}
              accessibilityRole="button"
              style={{
                minHeight: 56,
                borderRadius: radius.input,
                backgroundColor: active ? c.primaryContainer : c.surface2,
                borderWidth: active ? 2 : 1.5,
                borderColor: active ? c.primary : c.borderStrong,
                paddingHorizontal: space.lg,
                flexDirection: 'row',
                alignItems: 'center',
                justifyContent: 'space-between',
              }}
            >
              <Text style={[bodyStyle, { color: active ? c.onPrimaryContainer : c.text, fontWeight: '600' }]}>
                {o.native}
              </Text>
              {active ? <AppIcon name="check" size={20} color={c.onPrimaryContainer} /> : null}
            </Pressable>
          );
        })}
      </View>
    </SheetBackdrop>
  );
};

export const WhatsAppModal: React.FC<{
  visible: boolean;
  c: ColorTokens;
  mode: ThemeMode;
  lang: LangCode;
  scale: FontScaleOption;
  s: AppStrings;
  onClose: () => void;
}> = ({ visible, c, mode, lang, scale, s, onClose }) => {
  if (!visible) return null;
  const titleM = getTypeStyle('titleM', lang, scale);
  const bodyStyle = getTypeStyle('body', lang, scale);
  const sheetBg = mode === 'dark' ? c.surface3 : c.surface;

  return (
    <SheetBackdrop c={c} mode={mode} onClose={onClose} centered>
      <View
        style={[
          {
            width: '100%',
            maxWidth: 320,
            backgroundColor: sheetBg,
            borderRadius: radius.sheet,
            padding: space.xl,
            gap: space.md,
            borderWidth: 1,
            borderColor: c.border,
          },
          getSheetShadow(mode),
        ]}
      >
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.sm }}>
          <View
            style={{
              width: 40,
              height: 40,
              borderRadius: 20,
              backgroundColor: c.successBg,
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <AppIcon name="whatsapp" size={22} color={c.success} />
          </View>
          <Text style={[titleM, { color: c.text, flex: 1 }]}>{s.settings.whatsappModalTitle}</Text>
        </View>
        <Text style={[bodyStyle, { color: c.textSecondary }]}>{s.settings.whatsappStep}</Text>
        <View
          style={{
            backgroundColor: c.surface2,
            borderRadius: radius.input,
            padding: space.md,
            borderWidth: 1,
            borderColor: c.border,
          }}
        >
          <TabularId id="join voice2fix-demo" c={c} lang={lang} scale={scale} />
        </View>
        <VButton
          label={s.detail.back}
          variant="primary"
          fullWidth
          onPress={onClose}
          c={c}
          lang={lang}
          scale={scale}
        />
      </View>
    </SheetBackdrop>
  );
};
