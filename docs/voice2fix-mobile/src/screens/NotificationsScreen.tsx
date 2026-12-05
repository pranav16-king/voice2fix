import React from 'react';
import { Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { AppBar } from '../components/AppBar';
import { AppIcon } from '../components/AppIcon';
import { RestrictedNotice, VButton } from '../components/DesignSystem';
import type { NotificationItem } from '../data/demoData';
import type { AppStrings } from '../i18n/strings';
import type { ColorTokens, FontScaleOption, LangCode } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';

export interface NotificationsScreenProps {
  items: NotificationItem[];
  c: ColorTokens;
  lang: LangCode;
  scale: FontScaleOption;
  s: AppStrings;
  onBack: () => void;
  onOpenLang: () => void;
  onSelectNotification: (item: NotificationItem) => void;
  onMarkAllRead: () => void;
}

export const NotificationsScreen: React.FC<NotificationsScreenProps> = ({
  items,
  c,
  lang,
  scale,
  s,
  onBack,
  onOpenLang,
  onSelectNotification,
  onMarkAllRead,
}) => {
  const bodyStyle = getTypeStyle('body', lang, scale);
  const bodyS = getTypeStyle('bodyS', lang, scale);
  const captionStyle = getTypeStyle('caption', lang, scale);

  return (
    <View style={{ flex: 1, minHeight: 0, backgroundColor: c.bg }}>
      <AppBar
        title={s.notifications.title}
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
        contentContainerStyle={{ padding: space.lg, gap: space.md, paddingBottom: space.xxl }}
        showsVerticalScrollIndicator={false}
      >
        {items.some((n) => n.unread) ? (
          <View style={{ alignItems: 'flex-end' }}>
            <VButton
              label={s.notifications.markRead}
              variant="tertiary"
              icon="check"
              onPress={onMarkAllRead}
              c={c}
              lang={lang}
              scale={scale}
            />
          </View>
        ) : null}

        {items.map((item) => (
          <Pressable
            key={item.id}
            onPress={() => onSelectNotification(item)}
            accessibilityRole="button"
            style={({ pressed }) => [
              {
                backgroundColor: c.surface,
                borderRadius: radius.card,
                borderWidth: 1,
                borderColor: item.unread ? c.primary : c.border,
                padding: space.lg,
                gap: space.sm,
                opacity: pressed ? 0.86 : 1,
              },
              Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
            ]}
          >
            <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flex: 1 }}>
                {item.unread ? (
                  <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: c.accent }} />
                ) : null}
                <Text style={[bodyStyle, { color: c.text, fontWeight: '600', flex: 1 }]}>
                  {item.title[lang]}
                </Text>
              </View>
              <Text style={[captionStyle, { color: c.textTertiary }]}>{item.time}</Text>
            </View>

            {item.restricted ? (
              <RestrictedNotice text={item.body[lang]} c={c} lang={lang} scale={scale} />
            ) : (
              <Text style={[bodyS, { color: c.textSecondary }]}>{item.body[lang]}</Text>
            )}

            <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', gap: 4 }}>
              <AppIcon name="chevronRight" size={16} color={c.primary} />
            </View>
          </Pressable>
        ))}
      </ScrollView>
    </View>
  );
};
