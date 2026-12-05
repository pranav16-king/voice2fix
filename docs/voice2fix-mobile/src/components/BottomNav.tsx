import React from 'react';
import { Platform, Pressable, Text, View } from 'react-native';
import { AppIcon, type IconName } from './AppIcon';
import type { ColorTokens, FontScaleOption, LangCode } from '../theme/theme';
import { getTypeStyle, radius, size } from '../theme/theme';

export type MainTab = 'chat' | 'complaints' | 'settings';

export interface BottomNavProps {
  activeTab: MainTab;
  onSelectTab: (tab: MainTab) => void;
  labels: {
    chat: string;
    complaints: string;
    settings: string;
  };
  c: ColorTokens;
  lang: LangCode;
  scale?: FontScaleOption;
}

export const BottomNav: React.FC<BottomNavProps> = ({
  activeTab,
  onSelectTab,
  labels,
  c,
  lang,
  scale = 1,
}) => {
  const captionStyle = getTypeStyle('caption', lang, scale);

  const items: { id: MainTab; icon: IconName; label: string }[] = [
    { id: 'chat', icon: 'chat', label: labels.chat },
    { id: 'complaints', icon: 'list', label: labels.complaints },
    { id: 'settings', icon: 'settings', label: labels.settings },
  ];

  return (
    <View
      accessibilityRole="tablist"
      style={{
        minHeight: size.bottomNav,
        backgroundColor: c.surface,
        borderTopWidth: 1,
        borderTopColor: c.borderSubtle,
        flexDirection: 'row',
        alignItems: 'center',
        justifyContent: 'space-around',
        paddingHorizontal: 8,
        paddingVertical: 6,
      }}
    >
      {items.map((item) => {
        const active = item.id === activeTab;
        const fg = active ? c.primary : c.textSecondary;
        return (
          <Pressable
            key={item.id}
            onPress={() => onSelectTab(item.id)}
            accessibilityRole="tab"
            accessibilityState={{ selected: active }}
            accessibilityLabel={item.label}
            style={({ pressed }) => [
              {
                flex: 1,
                minHeight: 50,
                alignItems: 'center',
                justifyContent: 'center',
                gap: 3,
                opacity: pressed ? 0.8 : 1,
              },
              Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
            ]}
          >
            <View
              style={{
                paddingHorizontal: 16,
                paddingVertical: 4,
                borderRadius: radius.pill,
                backgroundColor: active ? c.primaryContainer : 'transparent',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <AppIcon name={item.icon} size={22} color={active ? c.onPrimaryContainer : fg} />
            </View>
            <Text
              style={[
                captionStyle,
                {
                  color: active ? c.primary : c.textSecondary,
                  fontWeight: active ? '700' : '500',
                  textAlign: 'center',
                },
              ]}
            >
              {item.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
};
