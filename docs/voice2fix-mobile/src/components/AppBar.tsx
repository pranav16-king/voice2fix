import React from 'react';
import { Platform, Pressable, Text, View } from 'react-native';
import { AppIcon } from './AppIcon';
import type { ColorTokens, FontScaleOption, LangCode } from '../theme/theme';
import { getTypeStyle, radius, size, space } from '../theme/theme';

export interface AppBarProps {
  title: string;
  lang: LangCode;
  langChipLabel: string;
  scale?: FontScaleOption;
  c: ColorTokens;
  onBack?: () => void;
  onOpenLang?: () => void;
  onOpenNotifications?: () => void;
  unreadCount?: number;
  backLabel?: string;
}

export const AppBar: React.FC<AppBarProps> = ({
  title,
  lang,
  langChipLabel,
  scale = 1,
  c,
  onBack,
  onOpenLang,
  onOpenNotifications,
  unreadCount = 0,
  backLabel = 'Back',
}) => {
  const titleStyle = getTypeStyle('titleL', lang, scale);
  const labelStyle = getTypeStyle('label', lang, scale);

  return (
    <View
      style={{
        minHeight: size.appBar,
        backgroundColor: c.surface,
        borderBottomWidth: 1,
        borderBottomColor: c.borderSubtle,
        paddingHorizontal: space.md,
        paddingVertical: 6,
        flexDirection: 'row',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: space.sm,
      }}
    >
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.sm, flex: 1 }}>
        {onBack ? (
          <Pressable
            onPress={onBack}
            accessibilityRole="button"
            accessibilityLabel={backLabel}
            style={({ pressed }) => [
              {
                width: 48,
                height: 48,
                borderRadius: radius.pill,
                alignItems: 'center',
                justifyContent: 'center',
                opacity: pressed ? 0.75 : 1,
              },
              Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
            ]}
          >
            <AppIcon name="back" size={24} color={c.text} />
          </Pressable>
        ) : (
          <View
            style={{
              width: 34,
              height: 34,
              borderRadius: 10,
              backgroundColor: c.primary,
              alignItems: 'center',
              justifyContent: 'center',
              marginLeft: 4,
            }}
          >
            <AppIcon name="mic" size={18} color={c.onPrimary} />
          </View>
        )}
        <Text style={[titleStyle, { color: c.text, flexShrink: 1 }]}>{title}</Text>
      </View>

      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
        {onOpenLang ? (
          <Pressable
            onPress={onOpenLang}
            accessibilityRole="button"
            accessibilityLabel={`Language: ${langChipLabel}`}
            style={({ pressed }) => [
              {
                minHeight: 48,
                justifyContent: 'center',
                paddingHorizontal: 2,
                opacity: pressed ? 0.8 : 1,
              },
              Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
            ]}
          >
            <View
              style={{
                flexDirection: 'row',
                alignItems: 'center',
                gap: 4,
                backgroundColor: c.surface2,
                borderWidth: 1,
                borderColor: c.border,
                borderRadius: radius.pill,
                paddingHorizontal: 12,
                paddingVertical: 6,
                minHeight: 32,
              }}
            >
              <Text style={[labelStyle, { color: c.text }]}>{langChipLabel}</Text>
            </View>
          </Pressable>
        ) : null}

        {onOpenNotifications ? (
          <Pressable
            onPress={onOpenNotifications}
            accessibilityRole="button"
            accessibilityLabel={
              unreadCount > 0 ? `Notifications, ${unreadCount} unread` : 'Notifications'
            }
            style={({ pressed }) => [
              {
                width: 48,
                height: 48,
                borderRadius: radius.pill,
                alignItems: 'center',
                justifyContent: 'center',
                opacity: pressed ? 0.75 : 1,
              },
              Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
            ]}
          >
            <View style={{ position: 'relative' }}>
              <AppIcon name="bell" size={22} color={c.text} />
              {unreadCount > 0 ? (
                <View
                  style={{
                    position: 'absolute',
                    top: -2,
                    right: -2,
                    width: 10,
                    height: 10,
                    borderRadius: 5,
                    backgroundColor: c.accent,
                    borderWidth: 1.5,
                    borderColor: c.surface,
                  }}
                />
              ) : null}
            </View>
          </Pressable>
        ) : null}
      </View>
    </View>
  );
};
